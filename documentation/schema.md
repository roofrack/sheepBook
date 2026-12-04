# sheepBook Database Entity-Relationship Diagram (ERD)

**Database Engine:** SQLite (`STRICT` tables, `PRAGMA foreign_keys = ON`)  
**Total Tables:** 13 (11 relational tables + 2 standalone configuration/formulary tables)  
**Read-Only Views:** 3 (`flock_overview`, `due_dates_overview`, `lambing_summary`)  
**Automated Triggers:** 4 (`trg_log_tag_replacement`, `trg_inherit_dam_owner_on_lambing`, `trg_block_shipment_during_withdrawal`, `trg_update_animal_status_on_movement`)

---

## 1. Visual Entity-Relationship Diagram

### Notation Guide
* **`PK`** = Primary Key | **`FK`** = Foreign Key | **`UK`** = Unique Key
* **`1:1`** = One-to-One (exact single match)
* **`1:M`** = One-to-Many (one parent record links to zero, one, or many child records)
* **`M:N`** = Many-to-Many (resolved via a composite-key junction table)

```text
                                     ┌──────────────────────────────────────────┐
                                     │                 animals                  │◄────────┐
                                     │──────────────────────────────────────────│         │
                                     │ PK  animal_id                            │         │ 1:M (Self-Referencing)
                                     │ UK  rfid_tag (15-digit ISO)              │         │ • dam_id -> animal_id
                                     │ UK  owner + visual_tag (COLLATE NOCASE)  │         │ • sire_id -> animal_id
                                     │     markings, name, sex (E/R/W/U), breed │         │ • foster_dam_id -> animal_id
                                     │     birth_date, death_date, status       │─────────┘
                                     │ FK  dam_id, sire_id                      │
                                     └────────────────────┬─────────────────────┘
                                                          │
        ┌─────────────────────┬───────────────────────────┼───────────────────────────┬──────────────────────────┐
        │ 1:M                 │ 1:M                       │ 1:M                       │ 1:M                      │ M:N (via junction tables)
        ▼                     ▼                           ▼                           ▼                          ▼
┌───────────────────┐ ┌───────────────────┐ ┌───────────────────────────┐ ┌───────────────────────┐ ┌──────────────────────────────┐
│    tag_history    │ │      weights      │ │      breeding_groups      │ │       lambings        │ │ Junction Tables (M:N):       │
│───────────────────│ │───────────────────│ │───────────────────────────│ │───────────────────────│ │ • breeding_ewes              │
│ PK  tag_hist_id   │ │ PK  weight_id     │ │ PK  breeding_id           │ │ PK  lambing_id        │ │ • treatment_animals          │
│ FK  animal_id     │ │ FK  animal_id     │ │ FK  ram_id -> animals     │ │ FK  ewe_id -> animals │ │ • movement_animals           │
│     tag_type      │ │     weigh_date    │ │     ram_in_date           │ │     lambing_date      │ └──────────────────────────────┘
│     old_value     │ │     weight_kg     │ │     ram_out_date          │ │     pen_number        │
│     new_value     │ │     weight_type   │ │     pasture_location      │ │     lambing_ease      │
│     changed_date  │ │     notes         │ └─────────────┬─────────────┘ │     stillborn_count   │
└───────────────────┘ └───────────────────┘               │               └───────────┬───────────┘
  ▲ Auto-populated by                                     │ 1:M                       │ 1:M (1 birth event
  │ trg_log_tag_replacement                               ▼                           ▼      to 1–4+ lambs)
                                            ┌───────────────────────────┐ ┌───────────────────────┐
                                            │       breeding_ewes       │ │   lambing_offspring   │
                                            │───────────────────────────│ │───────────────────────│
                                            │ PK,FK breeding_id         │ │ PK,FK animal_id ──────┼──► 1:1 with animals(animal_id)
                                            │ PK,FK ewe_id -> animals   │ │ FK    lambing_id      │
                                            └───────────────────────────┘ │ FK    foster_dam_id   │
                                                                          │       vigor_score     │
                                                                          │       rearing_type    │
                                                                          └───────────────────────┘
                                                                            ▲ Triggers trg_inherit_dam_owner_on_lambing


                         [ Many-to-Many (M:N) Group Treatments & Trailer Movements ]

┌─────────────────────────────────┐       ┌─────────────────────────┐       ┌─────────────────────────────────┐
│           treatments            │  1:M  │    treatment_animals    │  M:1  │             animals             │
│─────────────────────────────────│──────►│─────────────────────────│◄──────│─────────────────────────────────│
│ PK  treatment_id                │       │ PK,FK treatment_id      │       │ PK  animal_id                   │
│     treatment_date              │       │ PK,FK animal_id         │       │     (Core Flock Registry)       │
│     target_group, head_count    │       └─────────────────────────┘       └─────────────────────────────────┘
│     product_name, lot_number    │
│     dosage, withdrawal_end_date │
└─────────────────────────────────┘

┌─────────────────────────────────┐       ┌─────────────────────────┐       ┌─────────────────────────────────┐
│            movements            │  1:M  │    movement_animals     │  M:1  │             animals             │
│─────────────────────────────────│──────►│─────────────────────────│◄──────│─────────────────────────────────│
│ PK  movement_id                 │       │ PK,FK movement_id       │       │ PK  animal_id                   │
│     movement_date, movement_type│       │ PK,FK animal_id         │       │     (Core Flock Registry)       │
│     origin_pid, destination_pid │       │       price             │       └─────────────────────────────────┘
│     destination_name            │       │       carcass_weight_kg │
│     manifest_number             │       └─────────────────────────┘
└─────────────────────────────────┘         ▲ Guarded by trg_block_shipment_during_withdrawal
                                            ▲ Updates status via trg_update_animal_status_on_movement


                              [ Standalone Configuration & Barn Formulary ]

               ┌─────────────────────────────────┐       ┌─────────────────────────────────┐
               │            settings             │       │           medications           │
               │─────────────────────────────────│       │─────────────────────────────────│
               │ PK  key                         │       │ PK  med_id                      │
               │     value                       │       │ UK  product_name (NOCASE)       │
               │     updated_at                  │       │     default_dosage              │
               └─────────────────────────────────┘       │     default_withdrawal_days     │
                                                         │     notes                       │
                                                         └─────────────────────────────────┘
                                  *Standalone tables (no foreign keys)*
```
---

## 2. Cardinality & Referential Rules Summary

| Relationship | Cardinality | Foreign Key & Delete Behavior | Purpose |
| :--- | :---: | :--- | :--- |
| `animals` → `animals` | **1:M** | `dam_id`, `sire_id` (`ON DELETE SET NULL`) | Links biological mother and father to each offspring |
| `animals` → `tag_history` | **1:M** | `animal_id` (`ON DELETE CASCADE`) | Logs old/new RFID or visual tags automatically on tag swap |
| `animals` → `weights` | **1:M** | `animal_id` (`ON DELETE CASCADE`) | Stores all scale weigh-ins (`birth`, `weaning`, `60_day`, `sale`) |
| `animals` (Ram) → `breeding_groups` | **1:M** | `ram_id` (`ON DELETE RESTRICT`) | Tracks ram exposure windows and pasture locations |
| `breeding_groups` ↔ `animals` (Ewes) | **M:N** | `breeding_ewes(breeding_id, ewe_id)` (`CASCADE`) | Tracks which ewes were exposed to which ram |
| `animals` (Ewe) → `lambings` | **1:M** | `ewe_id` (`ON DELETE RESTRICT`) | Logs each birthing event, jug/pen number, and lambing ease |
| `lambings` → `lambing_offspring` | **1:M** | `lambing_id` (`ON DELETE CASCADE`) | Links 1–4+ lambs to their mother's birthing event |
| `lambing_offspring` ↔ `animals` | **1:1** | `animal_id` (`PK` & `FK`, `ON DELETE CASCADE`) | Gives each newborn lamb one birth detail row (`vigor_score`, `rearing_type`) |
| `treatments` ↔ `animals` | **M:N** | `treatment_animals(treatment_id, animal_id)` (`CASCADE`) | Tracks flock or individual dosing and active meat withdrawal dates |
| `movements` ↔ `animals` | **M:N** | `movement_animals(movement_id, animal_id)` (`CASCADE`) | Tracks trailer loads, BC Premises IDs (`origin_pid`/`destination_pid`), and prices |

---

## 3. Built-In Database Automation (Triggers & Views)

### Automated Triggers
1. **`trg_log_tag_replacement`**: Automatically writes an audit row to `tag_history` whenever `rfid_tag` or `visual_tag` is updated on an existing sheep.
2. **`trg_inherit_dam_owner_on_lambing`**: Automatically copies the mother's `owner` onto a newborn lamb when linked in `lambing_offspring` (if the lamb defaulted to `'Own'`).
3. **`trg_block_shipment_during_withdrawal`**: Aborts `INSERT` into `movement_animals` if `movement_type` is `'abattoir'` or `'sale'` and the sheep has an active treatment with `withdrawal_end_date >= movement_date`.
4. **`trg_update_animal_status_on_movement`**: Automatically updates `animals.status` (`processed`, `sold`, `off_farm`, `active`, or `deceased`) when a sheep is added to a movement load.

### Read-Only Views
* **`flock_overview`**: Joins `animals` with `dam` and `sire` tags so every sheep displays `dam_visual_tag` and `sire_visual_tag`.
* **`due_dates_overview`**: Computes `earliest_due_date` (`ram_in_date + 147 days`) and `latest_due_date` (`ram_out_date + 147 days`) for ewes that have not yet lambed since turn-in.
* **`lambing_summary`**: Flattens `lambings`, `lambing_offspring`, `animals` (dam, sire, lamb, foster dam), and birth `weights` into a single report view.

