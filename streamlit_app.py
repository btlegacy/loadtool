"""Heavy Haul Configurator - Streamlit host.

The configurator itself (drawing, axle-load solver, bridge formula, 3D view,
inventory screens) runs in the browser as a Streamlit component. This file
loads the saved data, hands it to the component, and writes it back when
someone presses Save in the app.
"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from hhc.inventory import merge_inventory
from hhc.storage import ConflictError, get_store

ROOT = Path(__file__).parent

st.set_page_config(page_title="Heavy Haul Configurator", page_icon="🚛", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(
    "<style>.block-container{padding:0.6rem 0.8rem 0;max-width:100%}"
    "iframe[title*='heavy_haul_configurator']{border:0}</style>",
    unsafe_allow_html=True,
)

configurator = components.declare_component("heavy_haul_configurator", path=str(ROOT / "hhc" / "component"))


def _github_settings() -> dict:
    try:
        return dict(st.secrets.get("github", {}))
    except Exception:  # no secrets file at all
        return {}


@st.cache_resource
def _store():
    return get_store(_github_settings())


store = _store()


def _load_into_session(note: str | None = None):
    state, version = store.load()
    s = st.session_state.get("hhc", {})
    st.session_state.hhc = {"state": state, "version": version, "mount": s.get("mount", 0) + 1,
                            "ack": None, "last_nonce": None, "unsaved": None, "note": note}


if "hhc" not in st.session_state:
    try:
        _load_into_session()
    except Exception as e:  # storage unreachable: fail loudly, never fall back to the seed silently
        st.error(f"Could not load the saved data from {store.label}: {e}")
        st.stop()

H = st.session_state.hhc


def _save(state: dict) -> None:
    H["version"] = store.save(state, H["version"])
    H["state"] = state


# ---------------- the configurator ----------------
value = configurator(state=H["state"], ack=H["ack"], key=f"hhc-{H['mount']}", default=None)

if isinstance(value, dict) and value.get("action") == "save" and value.get("nonce") != H["last_nonce"]:
    H["last_nonce"] = value["nonce"]
    try:
        _save(value["state"])
        H["ack"] = {"nonce": value["nonce"], "ok": True, "note": "Saved"}
        H["unsaved"] = None
    except ConflictError:
        H["unsaved"] = value["state"]
        H["ack"] = {"nonce": value["nonce"], "ok": False,
                    "error": "someone else saved first. Open the sidebar (›) to download your copy, then reload."}
    except Exception as e:  # network, permissions, etc.
        H["unsaved"] = value["state"]
        H["ack"] = {"nonce": value["nonce"], "ok": False, "error": f"{type(e).__name__}: {e}"}
    st.rerun()

# ---------------- sidebar: data, backups, inventory imports ----------------
with st.sidebar:
    st.header("Data")
    st.caption(f"Saved to: {store.label}")
    if store.ephemeral:
        st.warning("This is a local file. Streamlit Community Cloud erases it when the app restarts, "
                   "so add the GitHub settings described in the README to keep your data.")
    if H.get("note"):
        st.success(H["note"])
        H["note"] = None

    if H.get("unsaved"):
        st.error("Your last save did not go through.")
        st.download_button("Download your unsaved copy", json.dumps(H["unsaved"], indent=1),
                           "heavy-haul-unsaved.json", "application/json")

    if st.button("Reload saved data", help="Discards anything not saved in the app."):
        _load_into_session("Reloaded the saved data.")
        st.rerun()

    st.download_button("Download backup (.json)", json.dumps(H["state"], indent=1), "heavy-haul-backup.json",
                       "application/json", help="The last saved version.")

    backup = st.file_uploader("Restore a backup", type=["json"], key=f"backup-{H['mount']}")
    if backup is not None:
        try:
            restored = json.loads(backup.getvalue().decode("utf-8"))
            ok = all(k in restored for k in ("tractors", "trailers", "configs"))
        except Exception:
            ok = False
        if not ok:
            st.error("That file isn't a backup from this app.")
        elif st.button("Replace all data with this backup", type="primary"):
            try:
                _save(restored)
                _load_into_session("Backup restored.")
                st.rerun()
            except ConflictError:
                st.error("Someone saved meanwhile. Reload, then try again.")

    st.divider()
    st.header("Update inventory")
    st.caption("Upload newer exports of the trailer and truck lists (same columns as YTCTrailers.csv and "
               "ytctrucks.csv). Records are updated and new units added; nothing is deleted. "
               "Save your work in the app first.")
    tcsv = st.file_uploader("Trailers CSV", type=["csv"], key=f"tcsv-{H['mount']}")
    kcsv = st.file_uploader("Trucks CSV", type=["csv"], key=f"kcsv-{H['mount']}")
    if (tcsv or kcsv) and st.button("Merge into inventory", type="primary"):
        text = lambda f: f.getvalue().decode("utf-8-sig", errors="replace") if f else None
        try:
            new_state, report = merge_inventory(H["state"], text(tcsv), text(kcsv))
            _save(new_state)
            parts = [f"{len(report['trailers_added'])} trailers added", f"{len(report['tractors_added'])} tractors added"]
            if report["not_in_csv_trailers"]:
                parts.append("not in the trailer list: " + ", ".join(report["not_in_csv_trailers"]))
            if report["not_in_csv_tractors"]:
                parts.append("not in the truck list: " + ", ".join(report["not_in_csv_tractors"]))
            if report["axle_mismatch"]:
                parts.append("axle counts that differ: " + "; ".join(report["axle_mismatch"]))
            _load_into_session("Inventory updated. " + " · ".join(parts))
        except ConflictError:
            st.error("Someone saved meanwhile. Reload, then merge again.")
        except Exception as e:
            st.error(f"Could not read those files: {e}")
        else:
            st.rerun()
