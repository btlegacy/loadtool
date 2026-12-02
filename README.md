# Heavy Haul Configurator

Configure heavy-haul rigs (stepdecks, RGNs, stretch RGNs, drop-side lowboys, beam trailers, jeep/booster sets) and see axle loads, permit and legal limits, the U.S. Federal Bridge Formula, maximum payload and a 3D view. It also tracks your tractors and trailers. The app is modelled on Load Xpert Axle Load Calculation.

The app comes pre-loaded with your inventory: 41 tractors, 76 trailers and dollies, and 68 configurations from the spreadsheet and the YTC truck/trailer lists.

## What's in this folder

| Path | What it is |
|---|---|
| `streamlit_app.py` | The Streamlit app: loads and saves data, sidebar for backups and inventory imports |
| `hhc/component/index.html` | The configurator itself, which runs in the browser |
| `hhc/storage.py` | Where data is saved: a local file, or a JSON file in GitHub |
| `hhc/inventory.py` | Merges newer truck/trailer CSV exports into the inventory |
| `data/seed_state.json` | The starting data the app loads until something has been saved |
| `.streamlit/config.toml` | Theme and upload limit |
| `.streamlit/secrets.toml.example` | Template for the GitHub storage settings |

## 1. Put it on GitHub

1. Create a new repository on github.com. Make it **private**: the data includes VINs and plate numbers.
2. Upload everything in this folder: on the repo page choose **Add file → Upload files**, drag the folder contents in, and commit to `main`.
   Check that the `.streamlit` folder came along. If your file browser hides it, the app still runs without it; you only lose the theme setting.

## 2. Deploy on Streamlit Community Cloud

1. Go to share.streamlit.io and sign in with GitHub.
2. Choose **Create app → Deploy a public app from GitHub**, then pick your repository, branch `main` and main file `streamlit_app.py`.
3. Deploy. The app opens with your inventory.

An app built from a private repository is visible only to people you invite under the app's **Share** settings.

## 3. Turn on permanent saving (do this before real use)

Streamlit Community Cloud erases the app's disk whenever the app restarts or redeploys. Until you do this step, the sidebar shows a warning and saves are temporary.

With the GitHub settings in place, every **Save** in the app is committed to your repository as `data/state.json` on a separate branch, `hhc-data`. That gives you full history, and an old version can be restored from GitHub at any time. The separate branch matters: a commit to `main` would make Streamlit redeploy the app on every save.

1. Create a token. On GitHub go to **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   - Repository access: only this repository
   - Permissions → Repository permissions → **Contents: Read and write**
2. In Streamlit, open the app's **Settings → Secrets** and paste:

   ```toml
   [github]
   token = "github_pat_..."
   repo = "your-account/your-repo-name"
   branch = "hhc-data"
   path = "data/state.json"
   ```

3. Save the secrets. The app restarts and the sidebar shows "Saved to: GitHub …". The `hhc-data` branch is created on the first save.

If two people save at the same time, the second save is refused rather than overwriting the first. The sidebar then offers that person's unsaved copy as a download.

## Using it

- **Configure:** pick a tractor and trailer, press **Build configuration** and add loads. Drag loads along the deck in the 3D or side view. Use **Display** in the 3D view to show or hide the legal envelope, axle-group percentages and labels.
- **Stretch trailers:** rigs built on a stretch RGN or stretch flatbed show a **Stretch** slider above the drawing. It opens the trailer in the model's stop increments, up to its maximum. The axles, rear deck and any booster move back, and axle loads, bridge formula and length update. The well length (lower deck on a stepdeck, deck on a flatbed) shows above the side view, in the key figures and in the trailer's panel, and grows as the trailer stretches; on an RGN, lowboy or double drop you can type the closed well length in the trailer's panel. Set each model's maximum and stop spacing under **Inventory → Trailers → Stretch limits by model**. Three XL multi-axle models start from estimates; check them.
- **Commodities:** saved loads with their size, weight and an optional picture. On the Configure tab, pick one from **+ From commodities…** under Step 3 and it lands on the trailer with its dimensions filled in. The picture shows on the trailer in the side and 3D views. Add or edit commodities under **Inventory → Commodities**; uploaded pictures are shrunk and can have their white background removed. Any load can also be saved as a commodity from its panel. A commodity can also carry a **3D model**: upload an STL exported from CAD and the browser keeps its outside surfaces in detail (about 70,000 triangles, with hidden internal parts removed), scales it to the commodity's size and draws it with the graphics card in the 3D view. A 2-million-triangle file takes from several seconds to about half a minute, depending on the computer, with a rendered side view for the 2D drawing. If it lands facing backwards, use **Turn around** (or **Flip over** if it's upside down).
- **Permits:** pick a rig, type an origin and destination (city and state, or latitude, longitude) and, if needed, stops to go via. The tab lists every state on the route with its miles and, for this load, whether it needs an oversize or overweight permit, how many pilot cars (and height pole or police escort), whether it reaches superload or special-review levels, travel-time restrictions and an estimated fee. Totals and a route map sit above the table, and **Download permit summary** saves it as a CSV. Switch between Interstate and two-lane escort rules, remove a state or add one with its miles if your actual route differs. The rules for each state are under **Inventory → Permit rules**, where you can correct heights, lengths, superload thresholds, escort triggers, travel notes and fees.
- **Inventory:** set status, location, notes and tare for each unit. Search across unit number, make, model, VIN, plate and notes.
- **Save** is the button at the top right of the app (or Ctrl+S).
- **Sidebar** (open it with the › arrow at the top left):
  - download or restore a backup;
  - reload the saved data;
  - **Update inventory**: upload newer exports of the trailer and truck lists. Units are updated and new ones added; nothing is deleted.

## Run it on your own computer

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Without secrets it saves to `data/state.json` in this folder. To use GitHub storage locally, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill it in. Never commit that file; `.gitignore` already excludes it.

## Limits and assumptions

- **Equalized groups:** axles less than 9 ft apart on one unit are treated as one equalized group. Units are rigid and pinned at fifth wheels; boosters default to a rigid, load-sharing coupling, which you can change per unit.
- **Permit limits:** the permit profile (single, tandem and tridem limits, and pounds per inch of tire width) starts with example values. Set it to the rules of the states you run through.
- **Assumed values:** where the spreadsheet had no fifth-wheel position, tare or axle spacing, defaults were used. Those rigs show a "Check these values" banner until you mark them verified.
- **Ton ratings:** the 35/40/45/55/60-ton ratings are read from the trailer descriptions. Check the manufacturer's concentrated-load rating for short loads.
- **Permit estimates:** routes follow a simplified, built-in network of main truck highways, worked out in the browser with no outside map service, so the states and miles can differ from the route a permit office approves; bridges, construction, local roads and city permits are not checked. State limits come from GAO's survey of state permit practices (GAO-15-235SP, 2015) and the Trinity Logistics Over-Dimensional Shipping Guide (June 2025), with North Carolina and Oklahoma escort rules checked against their state rules. Fees are filled in only for states where a published schedule was found (TX, OK, MO, TN, NC, IA, MN, VT); other states use the default you set. Treat the results as planning estimates and confirm every move with each state's permit office.
