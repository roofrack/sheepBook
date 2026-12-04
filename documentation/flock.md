# `routes/flock.py` Walkthrough

`routes/flock.py` is the Flask Blueprint that handles every action on the main **Flock** page—loading the initial flock view, live visual-tag autocomplete, Bluetooth RFID scan lookups, and saving or updating sheep records without full page reloads.

---

## 1. Setup & Shared Helpers
* **`flock_bp = Blueprint("flock", __name__)`**: Groups all Flock URLs together so `app.py` can register them cleanly.
* **`fetch_animals_and_parents(conn, owner_filter="")`**: Queries `flock_overview` for all sheep (optionally filtered by `owner`) plus active ewes (`dams`), rams (`sires`), and distinct `owners` to populate the form dropdowns and table.
* **`get_flock_defaults(conn)`**: Reads `default_owner` and `default_breed` from the `settings` table so new animal forms pre-fill automatically.

---

## 2. Read & Lookup Routes (`GET`)
* **`GET /` (`index`)**: Renders the full `index.html` page on initial load with the blank Add form and Active Flock list.
* **`GET /animals/list` (`animals_list`)**: Refreshes just the `_animals_list.html` table when filtering by owner.
* **`GET /animals/new-form` (`new_animal_form`)**: Resets the top card back to a blank Add form (triggered when tapping **Clear** or **Cancel**).
* **`GET /animals/<animal_id>/edit-form` (`edit_animal_form`)**: Loads an existing sheep into `_animal_form.html` in royal blue Edit mode when tapping **Edit** in the table.
* **`GET /animals/search-visual` (`search_visual_tag`)**: Fires 200ms after typing in **Visible Tag** to return matching dropdown suggestions.
* **`GET /animals/lookup-visual` (`lookup_visual_tag_enter`)**: Fires when pressing **Enter** in **Visible Tag**—loads an exact match into Edit mode if found, or returns `204 No Content` so the cursor moves cleanly to **Owner \***.
* **`GET /animals/scan-rfid` (`scan_rfid_form`)**: Triggered automatically when the Gallagher HR4 wand scans a tag—opens the sheep in Edit mode if that 15-digit RFID already exists in `flock.db`, or pre-fills the green **RFID Tag** box for a brand-new sheep.

---

## 3. Write Routes (`POST`)
* **`POST /animals` (`add_animal`)**: Cleans and validates inputs (requiring at least one of Visual Tag, RFID Tag, or Markings), inserts the new sheep into `animals`, and returns both the refreshed Active Flock table and an out-of-band (`hx-swap-oob`) reset form.
* **`POST /animals/<animal_id>/edit` (`update_animal`)**: Validates and updates an existing sheep in `animals` (which automatically triggers `trg_log_tag_replacement` in SQLite if either ear tag changed), then returns the updated table and a fresh Add form.

---

## 4. Request Flow Summary

| User Action | HTTP Request | Route Function | What Updates on Screen |
| :--- | :--- | :--- | :--- |
| Open Flock tab | `GET /` | `index()` | Full page (`index.html`) |
| Type in Visible Tag | `GET /animals/search-visual` | `search_visual_tag()` | Autocomplete dropdown (`#visual-tag-results`) |
| Press Enter in Visible Tag | `GET /animals/lookup-visual` | `lookup_visual_tag_enter()` | Loads animal into `#animal-form-card` (or moves focus) |
| Scan tag with HR4 wand | `GET /animals/scan-rfid` | `scan_rfid_form()` | Loads animal or pre-fills RFID in `#animal-form-card` |
| Tap Edit on a sheep row | `GET /animals/<id>/edit-form` | `edit_animal_form()` | Switches `#animal-form-card` to blue Edit mode |
| Tap Clear / Cancel | `GET /animals/new-form` | `new_animal_form()` | Resets `#animal-form-card` to green Add mode |
| Tap Save Animal | `POST /animals` | `add_animal()` | Updates `#flock-section` + resets `#animal-form-card` |
| Tap Update Animal | `POST /animals/<id>/edit` | `update_animal()` | Updates `#flock-section` + resets `#animal-form-card` |

