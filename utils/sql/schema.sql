PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 1. MASTER FLOCK TABLE (Ewes, Rams, Wethers, and Newborn Lambs)
CREATE TABLE IF NOT EXISTS animals (
    animal_id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL DEFAULT 'Own' CHECK (length(trim(owner)) > 0),
    rfid_tag TEXT UNIQUE CHECK (rfid_tag IS NULL OR (length(rfid_tag) = 15 AND rfid_tag NOT GLOB '*[^0-9]*')),
    visual_tag TEXT,                        -- Barn/management tag e.g. '2026-042' (nullable)
    markings TEXT,                          -- Temporary paint/notes before tagging
    name TEXT,
    sex TEXT NOT NULL CHECK (sex IN ('E', 'R', 'W', 'U')), -- Ewe, Ram, Wether, Unknown
    birth_date TEXT CHECK (birth_date IS NULL OR birth_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    breed TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'sold', 'processed', 'off_farm', 'deceased', 'culled')),
    death_date TEXT CHECK (death_date IS NULL OR death_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    cause_of_death TEXT,                    -- e.g., 'predator', 'pneumonia', 'chilling', 'old_age'
    dam_id INTEGER REFERENCES animals(animal_id) ON DELETE SET NULL,
    sire_id INTEGER REFERENCES animals(animal_id) ON DELETE SET NULL,
    notes TEXT,
    CHECK (death_date IS NULL OR birth_date IS NULL OR death_date >= birth_date),
    CHECK (dam_id IS NULL OR dam_id != animal_id),
    CHECK (sire_id IS NULL OR sire_id != animal_id)
) STRICT;

-- 2. TAG REPLACEMENT AUDIT LOG (Tracks lost/replaced RFID or visual tags)
CREATE TABLE IF NOT EXISTS tag_history (
    history_id INTEGER PRIMARY KEY,
    animal_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    old_rfid_tag TEXT,
    old_visual_tag TEXT,
    replaced_date TEXT NOT NULL CHECK (replaced_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    reason TEXT
) STRICT;

-- 3. BREEDING / TUPPING GROUPS (Ram exposure windows for due-date predictions)
CREATE TABLE IF NOT EXISTS breeding_groups (
    breeding_id INTEGER PRIMARY KEY,
    ram_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE RESTRICT,
    ram_in_date TEXT NOT NULL CHECK (ram_in_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    ram_out_date TEXT CHECK (ram_out_date IS NULL OR ram_out_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    pasture_or_pen TEXT,
    notes TEXT,
    CHECK (ram_out_date IS NULL OR ram_out_date >= ram_in_date)
) STRICT;

-- 4. BREEDING EWES (Links ewes exposed to a specific ram in a breeding group)
CREATE TABLE IF NOT EXISTS breeding_ewes (
    breeding_id INTEGER NOT NULL REFERENCES breeding_groups(breeding_id) ON DELETE CASCADE,
    ewe_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    PRIMARY KEY (breeding_id, ewe_id)
) STRICT;

-- 5. LAMBING EVENTS (Mother's birthing event, including stillbirths/assisted)
CREATE TABLE IF NOT EXISTS lambings (
    lambing_id INTEGER PRIMARY KEY,
    ewe_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE RESTRICT,
    lambing_date TEXT NOT NULL CHECK (lambing_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    pen_number TEXT,                        -- e.g., 'Jug 1', 'Pen 4', '3'
    lambing_ease TEXT,                      -- e.g., 'unassisted', 'assisted', 'vet_pull'
    stillborn_count INTEGER NOT NULL DEFAULT 0 CHECK (stillborn_count >= 0),
    notes TEXT,
    UNIQUE (ewe_id, lambing_date)
) STRICT;

-- 6. LAMBING OFFSPRING (Links each live lamb 1-to-1 to its birth event & rearing ewe)
CREATE TABLE IF NOT EXISTS lambing_offspring (
    animal_id INTEGER PRIMARY KEY REFERENCES animals(animal_id) ON DELETE CASCADE,
    lambing_id INTEGER NOT NULL REFERENCES lambings(lambing_id) ON DELETE CASCADE,
    vigor_score INTEGER CHECK (vigor_score BETWEEN 1 AND 5),
    rearing_type TEXT NOT NULL DEFAULT 'biological'
        CHECK (rearing_type IN ('biological', 'fostered', 'bottle')),
    foster_dam_id INTEGER REFERENCES animals(animal_id) ON DELETE SET NULL,
    CHECK (foster_dam_id IS NULL OR foster_dam_id != animal_id),
    CHECK (
        (rearing_type = 'fostered' AND foster_dam_id IS NOT NULL) OR
        (rearing_type != 'fostered' AND foster_dam_id IS NULL)
    )
) STRICT;

-- 7. WEIGHTS (Single source of truth for birth, weaning, & sale weights)
CREATE TABLE IF NOT EXISTS weights (
    weight_id INTEGER PRIMARY KEY,
    animal_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    weigh_date TEXT NOT NULL CHECK (weigh_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    weight_kg REAL NOT NULL CHECK (weight_kg > 0),
    weight_type TEXT                        -- e.g., 'birth', 'weaning', '60_day', 'sale'
) STRICT;

-- 8. HEALTH & TREATMENTS (Flock/group or individual treatments & withdrawal dates)
CREATE TABLE IF NOT EXISTS treatments (
    treatment_id INTEGER PRIMARY KEY,
    treatment_date TEXT NOT NULL CHECK (treatment_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    target_group TEXT NOT NULL,             -- e.g., 'All 2026 Lambs', 'Breeding Ewes', 'Individual'
    head_count INTEGER,                     -- Optional: number of animals treated
    product_name TEXT NOT NULL,             -- e.g., 'Tasvax 8', 'Ivomec', 'Penicillin'
    lot_number TEXT,                        -- Vaccine/medication lot number
    dosage TEXT,                            -- e.g., '2 ml'
    withdrawal_end_date TEXT CHECK (withdrawal_end_date IS NULL OR withdrawal_end_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    notes TEXT,
    CHECK (withdrawal_end_date IS NULL OR withdrawal_end_date >= treatment_date)
) STRICT;

-- 9. TREATMENT ANIMALS (Links specific animals for drug withdrawal compliance)
CREATE TABLE IF NOT EXISTS treatment_animals (
    treatment_id INTEGER NOT NULL REFERENCES treatments(treatment_id) ON DELETE CASCADE,
    animal_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    PRIMARY KEY (treatment_id, animal_id)
) STRICT;

-- 10. MOVEMENTS & SHIPMENTS (1 row per trailer load, abattoir trip, or sale)
CREATE TABLE IF NOT EXISTS movements (
    movement_id INTEGER PRIMARY KEY,
    movement_date TEXT NOT NULL CHECK (movement_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    movement_type TEXT NOT NULL
        CHECK (movement_type IN ('abattoir', 'sale', 'pasture_out', 'pasture_in', 'purchase', 'death_disposal')),
    origin_pid TEXT,                        -- Farm/seller Premises ID
    destination_name TEXT,                  -- Abattoir, stockyard, buyer, or leased pasture
    destination_pid TEXT,                   -- Destination Premises ID for CCIA traceability
    manifest_number TEXT,                   -- Transport/CCIA manifest reference
    notes TEXT
) STRICT;

-- 11. MOVEMENT ANIMALS (Links individual animals to a shipment/movement)
CREATE TABLE IF NOT EXISTS movement_animals (
    movement_id INTEGER NOT NULL REFERENCES movements(movement_id) ON DELETE CASCADE,
    animal_id INTEGER NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    price REAL,                             -- Sale revenue or purchase cost per head
    carcass_weight_kg REAL CHECK (carcass_weight_kg IS NULL OR carcass_weight_kg > 0),
    PRIMARY KEY (movement_id, animal_id)
) STRICT;

-- 12. INDEXES FOR FAST LOOKUPS, TAG UNIQUENESS & AUDITS
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_owner_tag
    ON animals(owner, visual_tag)
    WHERE visual_tag IS NOT NULL AND status IN ('active', 'off_farm', 'culled');

CREATE INDEX IF NOT EXISTS idx_animals_visual_tag ON animals(visual_tag);
CREATE INDEX IF NOT EXISTS idx_animals_owner_status ON animals(owner, status);
CREATE INDEX IF NOT EXISTS idx_animals_dam_id ON animals(dam_id);
CREATE INDEX IF NOT EXISTS idx_animals_sire_id ON animals(sire_id);
CREATE INDEX IF NOT EXISTS idx_tag_history_animal_id ON tag_history(animal_id);
CREATE INDEX IF NOT EXISTS idx_breeding_groups_ram_id ON breeding_groups(ram_id);
CREATE INDEX IF NOT EXISTS idx_breeding_ewes_ewe_id ON breeding_ewes(ewe_id);
CREATE INDEX IF NOT EXISTS idx_lambings_ewe_id ON lambings(ewe_id);
CREATE INDEX IF NOT EXISTS idx_lambing_offspring_lambing_id ON lambing_offspring(lambing_id);
CREATE INDEX IF NOT EXISTS idx_lambing_offspring_foster_dam_id ON lambing_offspring(foster_dam_id);
CREATE INDEX IF NOT EXISTS idx_weights_animal_date ON weights(animal_id, weigh_date);
CREATE INDEX IF NOT EXISTS idx_treatments_withdrawal ON treatments(withdrawal_end_date);
CREATE INDEX IF NOT EXISTS idx_treatment_animals_animal_id ON treatment_animals(animal_id);
CREATE INDEX IF NOT EXISTS idx_movements_date ON movements(movement_date);
CREATE INDEX IF NOT EXISTS idx_movement_animals_animal_id ON movement_animals(animal_id);
-- 13. TRIGGERS

-- Automatically inherit the biological mother's owner onto newborn lambs
CREATE TRIGGER IF NOT EXISTS trg_inherit_dam_owner_on_lambing
AFTER INSERT ON lambing_offspring
BEGIN
    UPDATE animals
    SET owner = (
        SELECT dam.owner
        FROM lambings l
        JOIN animals dam ON l.ewe_id = dam.animal_id
        WHERE l.lambing_id = NEW.lambing_id
    )
    WHERE animal_id = NEW.animal_id;
END;

-- Block shipping an animal to abattoir or sale while inside a drug withdrawal window
CREATE TRIGGER IF NOT EXISTS trg_block_shipment_during_withdrawal
BEFORE INSERT ON movement_animals
WHEN (SELECT movement_type FROM movements WHERE movement_id = NEW.movement_id) IN ('abattoir', 'sale')
 AND EXISTS (
     SELECT 1
     FROM treatment_animals ta
     JOIN treatments t ON ta.treatment_id = t.treatment_id
     JOIN movements m ON m.movement_id = NEW.movement_id
     WHERE ta.animal_id = NEW.animal_id
       AND t.withdrawal_end_date IS NOT NULL
       AND t.withdrawal_end_date >= m.movement_date
 )
BEGIN
    SELECT RAISE(ABORT, 'Cannot ship animal to abattoir/sale during active drug withdrawal period');
END;

-- Automatically update animal status (and death_date if disposal) on movement
CREATE TRIGGER IF NOT EXISTS trg_update_animal_status_on_movement
AFTER INSERT ON movement_animals
BEGIN
    UPDATE animals
    SET
        status = CASE (SELECT movement_type FROM movements WHERE movement_id = NEW.movement_id)
            WHEN 'abattoir'       THEN 'processed'
            WHEN 'sale'           THEN 'sold'
            WHEN 'pasture_out'    THEN 'off_farm'
            WHEN 'pasture_in'     THEN CASE WHEN status NOT IN ('deceased', 'processed') THEN 'active' ELSE status END
            WHEN 'purchase'       THEN 'active'
            WHEN 'death_disposal' THEN 'deceased'
            ELSE status
        END,
        death_date = CASE
            WHEN (SELECT movement_type FROM movements WHERE movement_id = NEW.movement_id) = 'death_disposal'
            THEN COALESCE(death_date, (SELECT movement_date FROM movements WHERE movement_id = NEW.movement_id))
            ELSE death_date
        END
    WHERE animal_id = NEW.animal_id;
END;

-- Automatically mark animal deceased when death_date is updated
CREATE TRIGGER IF NOT EXISTS trg_set_deceased_on_death_date
AFTER UPDATE OF death_date ON animals
WHEN NEW.death_date IS NOT NULL AND NEW.status != 'deceased'
BEGIN
    UPDATE animals
    SET status = 'deceased'
    WHERE animal_id = NEW.animal_id;
END;

-- Automatically mark animal deceased when inserted with a death_date
CREATE TRIGGER IF NOT EXISTS trg_set_deceased_on_insert_with_death_date
AFTER INSERT ON animals
WHEN NEW.death_date IS NOT NULL AND NEW.status != 'deceased'
BEGIN
    UPDATE animals
    SET status = 'deceased'
    WHERE animal_id = NEW.animal_id;
END;

-- Automatically log replaced RFID or visual tags to tag_history
CREATE TRIGGER IF NOT EXISTS trg_log_tag_replacement
AFTER UPDATE OF rfid_tag, visual_tag ON animals
WHEN (OLD.rfid_tag IS NOT NULL AND NEW.rfid_tag IS NOT OLD.rfid_tag)
  OR (OLD.visual_tag IS NOT NULL AND NEW.visual_tag IS NOT OLD.visual_tag)
BEGIN
    INSERT INTO tag_history (animal_id, old_rfid_tag, old_visual_tag, replaced_date, reason)
    VALUES (
        OLD.animal_id,
        CASE WHEN NEW.rfid_tag IS NOT OLD.rfid_tag THEN OLD.rfid_tag ELSE NULL END,
        CASE WHEN NEW.visual_tag IS NOT OLD.visual_tag THEN OLD.visual_tag ELSE NULL END,
        date('now', 'localtime'),
        'Auto-logged tag replacement'
    );
END;

-- 14. HELPER VIEWS

-- View 1: Flock Overview (Includes owner + dam & sire visual tags)
CREATE VIEW IF NOT EXISTS flock_overview AS
SELECT
    a.animal_id,
    a.owner,
    a.visual_tag,
    a.rfid_tag,
    a.markings,
    a.sex,
    a.birth_date,
    a.breed,
    a.status,
    a.death_date,
    a.cause_of_death,
    dam.visual_tag AS dam_visual_tag,
    sire.visual_tag AS sire_visual_tag
FROM animals a
LEFT JOIN animals dam ON a.dam_id = dam.animal_id
LEFT JOIN animals sire ON a.sire_id = sire.animal_id;

-- View 2: Expected Due Dates (Includes ewe owner, hides ewes that already lambed)
CREATE VIEW IF NOT EXISTS due_dates_overview AS
SELECT
    bg.breeding_id,
    ewe.owner AS ewe_owner,
    ewe.visual_tag AS ewe_tag,
    ram.visual_tag AS ram_tag,
    bg.pasture_or_pen,
    bg.ram_in_date,
    bg.ram_out_date,
    date(bg.ram_in_date, '+147 days') AS earliest_due_date,
    date(bg.ram_out_date, '+147 days') AS latest_due_date
FROM breeding_groups bg
JOIN breeding_ewes be ON bg.breeding_id = be.breeding_id
JOIN animals ewe ON be.ewe_id = ewe.animal_id
JOIN animals ram ON bg.ram_id = ram.animal_id
WHERE ewe.status = 'active'
  AND NOT EXISTS (
      SELECT 1 FROM lambings l
      WHERE l.ewe_id = ewe.animal_id
        AND l.lambing_date >= bg.ram_in_date
  )
ORDER BY earliest_due_date ASC;

-- View 3: Complete Lambing Summary (Includes pen_number, owner, rearing ewe, & birth weight)
CREATE VIEW IF NOT EXISTS lambing_summary AS
SELECT
    l.lambing_id,
    l.lambing_date,
    l.pen_number,
    dam.owner AS owner,
    dam.visual_tag AS bio_dam_tag,
    sire.visual_tag AS sire_tag,
    l.lambing_ease,
    l.stillborn_count,
    lamb.animal_id AS lamb_id,
    lamb.visual_tag AS lamb_tag,
    lamb.rfid_tag AS lamb_rfid,
    lamb.markings AS lamb_markings,
    lamb.sex AS lamb_sex,
    lo.vigor_score,
    lo.rearing_type,
    foster.visual_tag AS foster_dam_tag,
    w.weight_kg AS birth_weight_kg,
    lamb.status AS current_status
FROM lambings l
JOIN animals dam ON l.ewe_id = dam.animal_id
LEFT JOIN lambing_offspring lo ON l.lambing_id = lo.lambing_id
LEFT JOIN animals lamb ON lo.animal_id = lamb.animal_id
LEFT JOIN animals sire ON lamb.sire_id = sire.animal_id
LEFT JOIN animals foster ON lo.foster_dam_id = foster.animal_id
LEFT JOIN weights w ON lamb.animal_id = w.animal_id AND w.weight_type = 'birth';

-- 15. APP SETTINGS (Key-Value Farm Preferences)
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
) STRICT;

INSERT OR IGNORE INTO settings (key, value) VALUES
    ('default_owner', 'Own'),
    ('default_breed', ''),
    ('weight_unit', 'kg');

CREATE TRIGGER IF NOT EXISTS trg_settings_updated_at
AFTER UPDATE ON settings
FOR EACH ROW
BEGIN
    UPDATE settings
    SET updated_at = datetime('now')
    WHERE key = NEW.key;
END;

-- 16. MEDICATIONS FORMULARY (Preset Drugs, Vaccines & Meat Withdrawal Days)
CREATE TABLE IF NOT EXISTS medications (
    medication_id           INTEGER PRIMARY KEY,
    name                    TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    active_ingredient       TEXT,
    default_withdrawal_days INTEGER NOT NULL DEFAULT 0 CHECK (default_withdrawal_days >= 0),
    notes                   TEXT
) STRICT;

