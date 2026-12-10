# 🐑 sheepBook `v1`

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Waitress-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-STRICT%20%2B%20WAL-003B57?logo=sqlite&logoColor=white)
![Bluetooth EID](https://img.shields.io/badge/Bluetooth-EID%20Wand-0082FC?logo=bluetooth&logoColor=white)
![Offline Ready](https://img.shields.io/badge/Offline-Ready-16a34a)

**Mobile-first, offline-ready sheep flock management & CFIA/CCIA traceability software built for fast, one-handed barn use on iPhone.**

Designed for real-world chute, jug, and pasture workflows—combining instant Bluetooth EID wand scanning, zero-page-reload HTMX forms, a strict relational SQLite database, and built-in regulatory safeguards (drug-withdrawal shipment blocks, premises-tagged movement manifests, and automatic animal-status transitions).

---

## 🎨 Visual Mode System (Glanceable Barn UI)

To prevent accidental edits when scanning sheep rapidly in the chute or lambing barn, the top tag hero bar changes color automatically based on what you are doing:

| Mode | Visual Indicator | When It Appears | Primary Action |
| :--- | :--- | :--- | :--- |
| 🟢 **Add Mode** | **Forest Green (`#16a34a`)** hero tag boxes & submit button | Default state on page load, after tapping **Clear**, or when scanning a **brand-new RFID tag** not yet in `flock.db` | **`Save Animal`** (creates a new flock record) |
| 🔵 **Edit Mode** | **Royal Blue (`#2563eb`)** hero tag boxes & submit button | Tapping **Edit** on a sheep row, picking from live **Visible Tag** autocomplete, or scanning an **existing RFID tag** | **`Update Animal`** (updates record & auto-logs any ear tag swap) |

---

## ✨ Key Features

### 📡 Live Bluetooth RFID Wand Integration (`scanner.py`)
* **Hands-Free EID Scanning:** Background worker auto-discovers paired Bluetooth Serial Port Profile (SPP) readers (**Gallagher HR4/HR5**, Allflex RS420/LPR, Tru-Test XRS2/SRS2, Datamars).
* **Real-Time Push (SSE):** Broadcasts live reader connection status (`● Gallagher HR4` / `○ Reader Offline`) and scanned 15-digit ISO tags straight to your iPhone via `/scanner-stream`.
* **Smart Lookup:** Scanning an ear tag immediately opens that sheep in 🔵 **Edit Mode** if known, or pre-fills the green RFID box in 🟢 **Add Mode** if new.

### 🏷️ Smart Tag Formatting & Multi-Owner Support
* **Auto-Normalized Visual Tags:** Typing `y42` automatically formats to `42Y` (digits first, uppercase letters second).
* **Multi-Owner Tracking:** Supports multiple owners (`Own`, custom owners) with owner-scoped visual tag uniqueness so two owners can share tag numbers without conflict.
* **Automatic Tag Replacement Audit:** Changing a sheep's visual or RFID tag automatically logs `old_value` → `new_value` in `tag_history` via SQLite triggers.

### 🚚 Movements & Traceability Manifest (`/movements`)
* **Chute Mode:** Scan sheep back-to-back with the wand to add them straight onto a load—one scan, one head, no form submit.
* **Six Movement Types:** Abattoir, Sale, Pasture Out, Pasture In, Purchase & Death Disposal—each with an eligibility rule and an automatic resulting animal status.
* **Withdrawal Safety Guard:** The `trg_block_shipment_during_withdrawal` trigger raises `ABORT` if you try to ship an animal to **abattoir** or **sale** while its meat withdrawal window is still open.
* **Manifest & CSV Export:** Per-head price and carcass weight (entered in **lbs**, stored in **kg**), downloadable CSV manifests, and auto-filled premises PIDs from Settings.
* **Safe Deletes:** Removing an animal or deleting a load recomputes the animal's status (`active` / `off_farm`) instead of leaving a stale record.

| Movement Type | Animal must currently be | Status after loading |
| :--- | :--- | :--- |
| **Abattoir** | `active` | `processed` |
| **Sale** | `active` | `sold` |
| **Pasture Out** | `active` | `off_farm` |
| **Pasture In / Purchase** | `off_farm` | `active` |
| **Death Disposal** | `active` / `off_farm` | `deceased` + `death_date` |

### 🛡️ Barn Reliability & Data Protection
* **Server Offline Detector:** Monitors connection health in real time and displays a bold red **`⚠ Server Offline — Do not save until reconnected`** banner within seconds if Wi-Fi drops or the server stops.
* **Double-Tap Save Lock:** Prevents duplicate records on slow barn Wi-Fi while requiring confirmation before committing writes.
* **Automated 24/7 Hot Backups:** Uses SQLite's `conn.backup()` API to save daily snapshots (`backups/flock_YYYY-MM-DD.db`, retaining 14 days) plus one-tap `.db` downloads to iPhone/iCloud from **Settings**.

### ⚙️ Settings & Barn Formulary (`/settings`)
* Configure farm-wide defaults (`default_owner`, `default_breed`, `weight_unit`) and your **Premises ID** (`premises_id`), which auto-fills movement origins/destinations.
* Maintain a reusable medication formulary (name, active ingredient, default dosage, meat withdrawal days) rendered through a zero-reload HTMX partial.
* One-tap `.db` download from the settings page for iPhone/iCloud archiving.

---

## 🗂️ Project Structure

```text
sheepBook_v1/
├── app.py                  # Flask entry point, Blueprint registration, Waitress server & background workers
├── db.py                   # SQLite connection helper, schema initializer & daily hot-backups
├── schema.sql              # 13 STRICT tables, 3 views & 7 automated triggers
├── scanner.py              # Bluetooth RFCOMM scanner worker & Server-Sent Events (/scanner-stream)
├── routes/
│   ├── flock.py            # Flock registry, live visual search, RFID scan lookup & CRUD routes
│   ├── movements.py        # Loads, Chute Mode scanning, lbs↔kg, CSV export & status engine
│   └── settings.py         # Farm defaults, premises ID, medication formulary & .db download
├── templates/
│   ├── base.html           # Sticky header, nav (Flock · Lambing · Movements + More ▾), reader pill & offline monitor
│   ├── flock.html          # Main Flock page & live keyboard/RFID/confirmation scripts
│   ├── _animal_form.html   # Green Add / Blue Edit hero tag form partial
│   ├── _animals_list.html  # Scrollable Active Flock table & owner filter partial
│   ├── movements.html      # Create Load, Chute Mode, edit drawer, manifest table & floating toast
│   ├── settings.html       # Farm preferences, medications & database backup page
│   └── _settings_meds.html # HTMX partial for the medications formulary
├── static/
│   ├── base.css            # Mobile-first CSS with floating labels & Add/Edit color themes
│   └── htmx.min.js         # Local HTMX library (100% offline-capable)
├── utils/                  # run / waitress / debug / backup helper scripts & SQL snippets
├── documentation/          # schema.md, flock.md, SCANNER_SETUP.md & overview notes
└── backups/                # Daily flock_YYYY-MM-DD.db snapshots (14-day retention)
```

---

## 🚀 Quick Start

### 1. Start the Server
```bash
source .venv/bin/activate
python app.py
```
By default `app.py` serves the app through **Waitress** (`host=0.0.0.0`, `threads=32`, `channel_timeout=30`) so multiple phones can poll the scanner SSE stream without starving threads. For development, use the Flask reloader instead:
```bash
FLASK_DEBUG=1 python app.py
```
*(To keep your laptop awake in the barn even with the lid closed, use `utils/waitress-server.sh`:)*
```bash
systemd-inhibit --what=handle-lid-switch --who="Flask App" --why="Running local server" python app.py
```

### 2. Open on iPhone
Connect your iPhone to the same local Wi-Fi network and open:
```text
http://<laptop-ip-address>:5000
```
*(Tip: In iOS Safari, tap **Share → Add to Home Screen** for a full-screen app experience.)*

---

## 🗺️ Roadmap

- [x] **Flock Registry** — Add/Edit animals, live RFID scanning, tag history triggers & owner filtering
- [x] **Settings & Formulary** — Farm defaults, premises ID, medication list & automated/manual `.db` backups
- [x] **Movements** — Trailer load manifests with BC Premises IDs, Chute Mode scanning, lbs↔kg weights, CSV export & automatic withdrawal safety blocks
- [ ] **Lambing** — Mobile jug entry (ewe scan, pen number, lambing ease, 1–4 lambs, birth weights & vigor scores)
- [ ] **Weights** — Chute weigh-in mode with live Average Daily Gain (ADG) calculation
- [ ] **Treatments** — Flock or individual dosing with automatic meat withdrawal countdowns

