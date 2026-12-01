"""Merge truck and trailer inventory exports (CSV) into the configurator data.

Columns expected (as in YTCTrailers.csv / ytctrucks.csv):
  trailers: unit_number, description, type, subtype, make, model, year, tire_size, vin,
            plate_number, plate_number_state, in_service date, length, width, deck_height,
            empty_weight, axles, pony motor, RCB
  trucks:   unit_number, Type, year, make, model, vin, plate_number, plate_number_state,
            Class, axles, Engine
Running it again with a newer export updates the records and adds new units; nothing is deleted.
"""
import copy
import csv
import io
import re


def num(v):
    v = (v or '').replace('$', '').replace(',', '').strip()
    try:
        return float(v)
    except ValueError:
        return None


def tire_in(size):
    s = (size or '').strip()
    m = re.match(r'^(\d{3})', s)
    if m:
        return round(int(m.group(1)) / 25.4, 2)
    m = re.match(r'^(\d+)R', s)
    if m:
        return float(m.group(1))
    return None


def ttype(sub, desc):
    d = desc.lower()
    if sub == 'SD': return 'Stepdeck'
    if sub == 'FLAT': return 'Flatbed'
    if sub == 'XFLAT': return 'Stretch flatbed'
    if 'beam' in d or sub == 'DB': return 'Beam'
    if sub == '3+1': return 'Drop side lowboy' if 'drop side' in d else 'RGN'
    if sub in ('2RGN', '3RGN', '4RGN'): return 'RGN'
    if sub == 'XRGN' or 'stretch' in d: return 'Stretch RGN'
    if sub in ('2+3+2', '3+3+3'): return 'Lowboy'
    if sub == 'XTANK': return 'Double drop'
    return None
CAT = {'JEEP': 'jeep', 'DOLLY': 'dolly'}


def tire_dia(size):
    s = (size or '').replace(' ', '')
    m = re.match(r'^(\d{3})(\d{2})R(\d+(?:\.\d)?)', s)
    if m:
        return round(float(m.group(3)) + 2 * int(m.group(1)) * int(m.group(2)) / 100 / 25.4, 1)
    m = re.match(r'^(\d+)R(\d+(?:\.\d)?)', s)
    if m:
        return round(float(m.group(2)) + 2 * float(m.group(1)) * 0.86, 1)
    return None


def clean(s):
    return (s or '').strip()



def _rows(text):
    if not text:
        return None
    return [r for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))) if (r.get('unit_number') or '').strip()]


def merge_inventory(state, trailers_csv=None, trucks_csv=None):
    """Return (new_state, report). The input state is not modified."""
    data = copy.deepcopy(state)
    tr_rows, tk_rows = _rows(trailers_csv), _rows(trucks_csv)
    report = {'trailers_added': [], 'tractors_added': [], 'merged': [], 'not_in_csv_trailers': [], 'not_in_csv_tractors': [], 'axle_mismatch': []}
    by_base = {}
    for t in data['trailers']:
        t.setdefault('base', t['id'])
        t.setdefault('tag', '')
    for t in data['trailers']:
        b = t['base']
        if b in by_base:
            keep = by_base[b]
            report['merged'].append(f"{t['id']} → {b}")
            if not keep.get('units') and t.get('units'):
                keep['units'] = t['units']
            if not keep.get('tare') and t.get('tare'):
                keep['tare'] = t['tare']
            if not keep['tag'] and t['tag']:
                keep['tag'] = t['tag']
            if t['tag'] and t['tag'] not in keep['tag'].split(', '):
                keep['tag'] = ', '.join(x for x in [keep['tag'], t['tag']] if x)
        else:
            t = dict(t)
            t.setdefault('sheetName', t['id'])
            t['id'] = b
            by_base[b] = t
    for c in data['configs']:
        if c['trailer']:
            c['trailer'] = re.match(r'^(\S+)', c['trailer']).group(1)

    csv_ids = set()
    for r in tr_rows or []:
        uid = clean(r['unit_number'])
        csv_ids.add(uid)
        sub = clean(r['subtype']).upper()
        info = {
            'desc': clean(r['description']), 'subtype': sub, 'make': clean(r['make']), 'model': clean(r['model']), 'year': clean(r['year']),
            'tireSize': clean(r['tire_size']), 'vin': clean(r['vin']), 'plate': clean(r['plate_number']), 'plateState': clean(r['plate_number_state']),
            'inService': clean(r['in_service date']), 'lengthFt': num(r['length']), 'deckHt': num(r['deck_height']), 'pony': clean(r['pony motor']), 'rcb': clean(r['RCB']),
            'csvAxles': int(num(r['axles'])) if num(r['axles']) else None,
        }
        m = re.search(r'(\d+)\s*ton', info['desc'], re.I)
        info['capTons'] = int(m.group(1)) if m else None
        cat = CAT.get(sub, 'trailer')
        t = by_base.get(uid)
        if not t:
            t = {'id': uid, 'base': uid, 'tag': '', 'extra': '', 'status': 'Available', 'location': '', 'notes': '', 'type': ttype(sub, clean(r['description'])) or 'Flatbed',
                 'tare': num(r['empty_weight']), 'width': num(r['width']) or 102, 'units': None, 'lite': ''}
            by_base[uid] = t
            report['trailers_added'].append(uid)
        else:
            if ttype(sub, info['desc']):
                t['type'] = ttype(sub, info['desc'])
            if num(r['empty_weight']) and not t.get('tare'):
                t['tare'] = num(r['empty_weight'])
            if num(r['width']):
                t['width'] = num(r['width'])
        t.update(info)
        t['cat'] = cat
        # template geometry for trailers that have none
        if cat == 'trailer' and not t.get('units') and info['csvAxles']:
            n = info['csvAxles']
            L = (info['lengthFt'] or 48) * 12
            rear = L - 36
            flip = sub in ('3+1', 'DB') and n >= 2
            main = n - 1 if flip else n
            sp = 60 if sub == '4RGN' else 54
            last = rear - (150 if flip else 30)
            ax = [{'x': round(last - (main - 1 - i) * sp), 'lim': 20000, 'tires': 4, 'tw': 11, 'lift': False} for i in range(main)]
            if flip:
                ax.append({'x': round(last + 120), 'lim': 20000, 'tires': 4, 'tw': 11, 'lift': False})
            cen = sum(a['x'] for a in ax[:main]) / main
            t['units'] = [{'kind': 'trailer', 'label': uid, 'tare': t.get('tare') or 20000, 'tareCG': round(0.55 * cen), 'axles': ax, 'hitch': None,
                           'front': -36, 'rear': round(rear), 'deckType': t['type'], 'width': t['width'], 'assumedGeo': True}]

    for b, t in by_base.items():
        if tr_rows and b not in csv_ids:
            report['not_in_csv_trailers'].append(b)
        if t.get('type') == 'Lowboy (jeep/booster)':
            t['type'] = 'Lowboy'
        tw = tire_in(t.get('tireSize'))
        td = tire_dia(t.get('tireSize'))
        cap = t['capTons'] * 2000 if t.get('capTons') else None
        for u in (t.get('units') or []):
            for a in u['axles']:
                if tw: a['tw'] = tw
                if td: a['td'] = td
            if u['kind'] == 'trailer':
                u['deckType'] = t['type']
                u['width'] = t.get('width') or u.get('width') or 102
                if t.get('deckHt'):
                    u['deck'] = dict(u.get('deck') or {}, lo=round(t['deckHt']))
                if cap:
                    u['cap'] = cap
        if t.get('units'):
            t['axles'] = sum(len(u['axles']) for u in t['units'])

    # apply to configs' trailer units
    for c in data['configs']:
        t = by_base.get(c['trailer']) if c['trailer'] else None
        if not t:
            continue
        tw = tire_in(t.get('tireSize'))
        td = tire_dia(t.get('tireSize'))
        for u in c['units'][1:]:
            for a in u['axles']:
                if tw: a['tw'] = tw
                if td: a['td'] = td
            if u['kind'] == 'trailer':
                u['deckType'] = t['type']
                u['width'] = t.get('width') or u.get('width') or 102
                if t.get('deckHt'):
                    u['deck'] = dict(u.get('deck') or {}, lo=round(t['deckHt']))
                if t.get('capTons'):
                    u['cap'] = t['capTons'] * 2000
                if 'trailer tare' in c['assumed'] and t.get('tare'):
                    share = sum(x['tare'] for x in c['units'][1:] if x['kind'] != 'trailer')
                    u['tare'] = round(t['tare'] - share)
                    c['assumed'].remove('trailer tare')
        c['trailerType'] = t['type']

    data['trailers'] = sorted(by_base.values(), key=lambda t: (t.get('cat') != 'trailer', t['id']))

    # ---- tractors ----
    tmap = {t['id']: t for t in data['tractors']}
    tk_ids = set()
    for r in tk_rows or []:
        uid = clean(r['unit_number'])
        tk_ids.add(uid)
        info = {'year': clean(r['year']), 'make': clean(r['make']), 'model': clean(r['model']), 'vin': clean(r['vin']), 'plate': clean(r['plate_number']),
                'plateState': clean(r['plate_number_state']), 'cls': clean(r['Class']), 'csvAxles': int(num(r['axles'])) if num(r['axles']) else None, 'engine': clean(r['Engine'])}
        t = tmap.get(uid)
        if not t:
            t = {'id': uid, 'status': 'Available', 'location': '', 'notes': '', 'tires': {}, 'unit': None, 'tare': None}
            data['tractors'].append(t)
            tmap[uid] = t
            report['tractors_added'].append(uid)
        t.update(info)
        if t.get('unit') and info['csvAxles'] and len(t['unit']['axles']) != info['csvAxles']:
            report['axle_mismatch'].append(f"{uid}: measured {len(t['unit']['axles'])}, list says {info['csvAxles']}")
    for t in data['tractors']:
        if tk_rows and t['id'] not in tk_ids:
            report['not_in_csv_tractors'].append(t['id'])
    # configs whose tractor geometry was assumed: use the list's axle count
    for c in data['configs']:
        t = tmap.get(c['tractor'])
        u = c['units'][0]
        if t and 'tractor axle spacing' in c['assumed'] and t.get('csvAxles') == 4 and len(u['axles']) == 3:
            u['axles'] = [{'x': 0, 'lim': 12000, 'tires': 2, 'tw': 11, 'lift': False}, {'x': 186, 'lim': 20000, 'tires': 2, 'tw': 10.04, 'lift': False},
                          {'x': 240, 'lim': 20000, 'tires': 4, 'tw': 11, 'lift': False}, {'x': 294, 'lim': 20000, 'tires': 4, 'tw': 11, 'lift': False}]
            u['hitch'] = 261
            u['rear'] = 334
    data['tractors'].sort(key=lambda t: t['id'])
    return data, report
