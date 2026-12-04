# sheepBook Project Structure & File Overview

```text
sheepBook_v1/
├── app.py                  # Starts the web server & connects all pages together
├── db.py                   # Opens flock.db and creates tables from schema.sql
├── schema.sql              # Blueprint for all database tables, rules, triggers & views
├── scanner.py              # Listens to your Gallagher HR4 Bluetooth wand in the background
├── flock.db                # Your actual SQLite database file holding all farm records
│
├── routes/
│   ├── flock.py            # Handles adding, searching, editing & listing animals
│   └── settings.py         # Handles farm defaults, medications list & database backups
│
├── templates/
│   ├── base.html           # Shared top bar, scanner status pill, gear icon & navigation tabs
│   ├── index.html          # Main Flock page (combines the form card & active flock list)
│   ├── _animal_form.html   # The Add / Edit animal form card at the top of the Flock page
│   ├── _animals_list.html  # The Active Flock table card at the bottom of the Flock page
│   ├── settings.html       # Settings page (Farm Defaults, Medications & Backup cards)
│   └── _settings_meds.html # The Medications table & add/remove form inside Settings
│
└── static/
    ├── base.css            # All visual styling (colors, mobile layout, buttons, tag boxes)
    └── htmx.min.js         # Lets buttons & search boxes update parts of the page without reloads
```

---

## What Each Group of Files Does

### 1. Core App & Hardware (`app.py`, `db.py`, `schema.sql`, `scanner.py`, `flock.db`)
* **`app.py`**: The main entry point you run (`venv/bin/python app.py`). It starts Flask, launches the background Bluetooth scanner thread, streams live scan events to your browser, and connects the `flock` and `settings` routes.
* **`db.py`**: Manages connections to `flock.db` with foreign keys enabled and automatically runs `schema.sql` on startup so all tables exist.
* **`schema.sql`**: Defines your database structure—13 `STRICT` tables (`animals`, `lambings`, `weights`, `treatments`, `movements`, `settings`, `medications`, etc.), data validation rules, helper views, and automatic triggers (like logging replaced ear tags or blocking shipments during drug withdrawal).
* **`scanner.py`**: Connects directly to your Gallagher HR4 reader over Linux Bluetooth (`RFCOMM`), cleans incoming 15-digit ISO RFID numbers, formats visual tags, and pushes scans to open browsers.
* **`flock.db`**: The single file containing all your farm's data—easy to copy or download as a backup anytime.

### 2. Backend Logic (`routes/`)
* **`routes/flock.py`**: Powers everything on the **Flock** tab—loading the page, live visual-tag autocomplete, looking up scanned RFID tags, and saving or updating sheep records.
* **`routes/settings.py`**: Powers the **Settings** (`⚙`) page—saving default owner/breed/units, adding/removing medications and withdrawal days, and downloading `.db` backup files.

### 3. Web Pages & Reusable Cards (`templates/`)
* **`templates/base.html`**: The outer frame shared by every page—holds the dark top header, live Bluetooth reader indicator, toggling `⚙` Settings icon, and tab bar.
* **`templates/index.html`**: The **Flock** tab layout plus lightweight JavaScript for live visual-tag formatting (`y42` → `42Y`), Enter-key focus jumping, and receiving Bluetooth RFID scans.
* **`templates/_animal_form.html` & `templates/_animals_list.html`**: The two main cards on the **Flock** page—kept in separate files so HTMX can refresh just the form or just the table after you save, edit, or scan a sheep.
* **`templates/settings.html` & `templates/_settings_meds.html`**: The **Settings** page and its live-updating medications list card.

### 4. Styling & Interactivity (`static/`)
* **`static/base.css`**: Controls the mobile-friendly iPhone layout, large green/blue tag boxes, floating field labels, and button colors.
* **`static/htmx.min.js`**: Local copy of HTMX (works completely offline in the barn with no internet needed) that swaps HTML snippets smoothly when you type, tap **Edit**, or save records.

