# 🐑 sheepBook `v1`

![Python](https://shields.io)
![Flask](https://shields.io)
![SQLite](https://shields.io)
![Bluetooth EID](https://shields.io)
![Offline Ready](https://shields.io)

**Mobile-first, offline-ready sheep flock management & CFIA/CCIA traceability software built for fast, one-handed barn use on iPhone.**

Designed for real-world chute, jug, and pasture workflows—combining instant Bluetooth EID wand scanning, zero-page-reload HTMX forms, and a strict relational SQLite database with built-in regulatory safeguards.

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

### 🛡️ Barn Reliability & Data Protection
* **Server Offline Detector:** Monitors connection health in real time and displays a bold red **`⚠ Server Offline — Do not save until reconnected`** banner within seconds if Wi-Fi drops or the server stops.
* **Double-Tap Save Lock:** Prevents duplicate records on slow barn Wi-Fi while requiring confirmation before committing writes.
* **Automated 24/7 Hot Backups:** Uses SQLite's `conn.backup()` API to save daily snapshots (`backups/flock_YYYY-MM-DD.db`, retaining 14 days) plus one-tap `.db` downloads to iPhone/iCloud from **Settings**.

### ⚙️ Settings & Barn Formulary (`/settings`)
* Configure farm-wide defaults (`default_owner`, `default_breed`, `weight_unit`).
* Maintain a reusable medication formulary with default dosages and meat withdrawal days.

---

## 🗂️ Project Structure

```text
sheepBook_v1/
├── app.py                  # Flask entry point, Blueprint registration & background workers
├── db.py                   # SQLite connection helper, schema initializer & daily hot-backups
├── schema.sql              # 13 STRICT tables, 3 views & 4 automated triggers
├── scanner.py              # Bluetooth RFCOMM scanner worker & Server-Sent Events (/scanner-stream)
├── routes/
│   ├── flock.py            # Flock registry, live visual search, RFID scan lookup & CRUD routes
│   └── settings.py         # Farm defaults, medication formulary & manual .db backup download
├── templates/
│   ├── base.html           # Sticky mobile header, live reader pill & server-offline monitor
│   ├── flock.html          # Main Flock page & live keyboard/RFID/confirmation scripts
│   ├── _animal_form.html   # Green Add / Blue Edit hero tag form partial
│   ├── _animals_list.html  # Scrollable Active Flock table & owner filter partial
│   └── settings.html       # Farm preferences, medications & database backup page
└── static/
    ├── base.css            # Mobile-first CSS with floating labels & Add/Edit color themes
    └── htmx.min.js         # Local HTMX library (100% offline-capable)
```

---

## 🚀 Quick Start

### 1. Start the Server
```bash
venv/bin/python app.py
```
*(To keep your laptop awake in the barn even with the lid closed:)*
```bash
systemd-inhibit --what=handle-lid-switch:sleep venv/bin/python app.py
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
- [x] **Settings & Formulary** — Farm defaults, medication list & automated/manual `.db` backups
- [ ] **Lambing** — Mobile jug entry (ewe scan, pen number, lambing ease, 1–4 lambs, birth weights & vigor scores)
- [ ] **Weights** — Chute weigh-in mode with live Average Daily Gain (ADG) calculation
- [ ] **Treatments** — Flock or individual dosing with automatic meat withdrawal countdowns
- [ ] **Movements** — Trailer load manifests with BC Premises IDs & automatic withdrawal safety blocks

