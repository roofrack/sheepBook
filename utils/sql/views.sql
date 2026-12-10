-- Learn and use views. Can add them later.

--Quick Head Count by Owner, Status & Sex
--Gives you an instant tally of how many ewes, rams, and wethers belong
--to you vs. your neighbour
CREATE VIEW IF NOT EXISTS owner_flock_inventory AS
SELECT
    owner,
    status,
    sex,
    COUNT(*) AS head_count
FROM animals
GROUP BY owner, status, sex
ORDER BY owner ASC, status ASC, sex ASC;

--active_withdrawals (Pre-Slaughter Food Safety Check)
--Shows any active sheep currently inside a medication withdrawal window
--(comparing against today's local date automatically) so you can check 
--clearance at a glance before loading a trailer:
CREATE VIEW IF NOT EXISTS active_withdrawals AS
SELECT
    a.animal_id,
    a.owner,
    a.visual_tag,
    a.rfid_tag,
    t.product_name,
    t.treatment_date,
    t.withdrawal_end_date,
    CAST(julianday(t.withdrawal_end_date) - julianday(date('now', 'localtime')) AS INTEGER) AS days_remaining
FROM animals a
JOIN treatment_animals ta ON a.animal_id = ta.animal_id
JOIN treatments t ON ta.treatment_id = t.treatment_id
WHERE a.status = 'active'
  AND t.withdrawal_end_date IS NOT NULL
  AND t.withdrawal_end_date >= date('now', 'localtime')
ORDER BY t.withdrawal_end_date ASC;

--lamb_growth_adg (Birth-to-Weaning Growth & ADG)
--Automatically pairs each lamb's 'birth' weight and 'weaning' weight, calculating 
--total gain, age in days, and Average Daily Gain (ADG):
CREATE VIEW IF NOT EXISTS lamb_growth_adg AS
SELECT
    a.animal_id,
    a.owner,
    COALESCE(a.visual_tag, a.markings) AS lamb_id_label,
    a.sex,
    dam.visual_tag AS dam_tag,
    sire.visual_tag AS sire_tag,
    b.weight_kg AS birth_kg,
    w.weight_kg AS weaning_kg,
    ROUND(w.weight_kg - b.weight_kg, 2) AS total_gain_kg,
    CAST(julianday(w.weigh_date) - julianday(b.weigh_date) AS INTEGER) AS days_to_weaning,
    ROUND(
        (w.weight_kg - b.weight_kg) / (julianday(w.weigh_date) - julianday(b.weigh_date)),
        3
    ) AS adg_kg_per_day
FROM animals a
JOIN weights b ON a.animal_id = b.animal_id AND b.weight_type = 'birth'
JOIN weights w ON a.animal_id = w.animal_id AND w.weight_type = 'weaning'
LEFT JOIN animals dam ON a.dam_id = dam.animal_id
LEFT JOIN animals sire ON a.sire_id = sire.animal_id
WHERE julianday(w.weigh_date) > julianday(b.weigh_date)
ORDER BY adg_kg_per_day DESC;

--ewe_weaning_performance (Total Pounds/Kg Raised per Ewe)
--Calculates each ewe's annual weaning productivity by year—crediting foster
--mothers accurately using COALESCE(foster_dam_id, ewe_id) and excluding bottle lambs
--so milk/mothering performance stays fair:
CREATE VIEW IF NOT EXISTS ewe_weaning_performance AS
SELECT
    substr(l.lambing_date, 1, 4) AS lambing_year,
    rearing_ewe.owner AS ewe_owner,
    rearing_ewe.visual_tag AS ewe_tag,
    COUNT(lo.animal_id) AS lambs_weaned,
    ROUND(SUM(w.weight_kg), 2) AS total_weaned_kg,
    ROUND(AVG(w.weight_kg), 2) AS avg_lamb_weaning_kg
FROM lambing_offspring lo
JOIN lambings l ON lo.lambing_id = l.lambing_id
JOIN animals rearing_ewe ON COALESCE(lo.foster_dam_id, l.ewe_id) = rearing_ewe.animal_id
JOIN weights w ON lo.animal_id = w.animal_id AND w.weight_type = 'weaning'
WHERE lo.rearing_type != 'bottle'
GROUP BY lambing_year, rearing_ewe.animal_id
ORDER BY lambing_year DESC, total_weaned_kg DESC;

--movement_manifest_summary (CCIA Traceability & Carcass Returns)
--Flattens every shipment with each animal's owner, 15-digit CCIA RFID tag,
--visual tag, Premises IDs, sale price, and carcass hanging weight:
CREATE VIEW IF NOT EXISTS movement_manifest_summary AS
SELECT
    m.movement_id,
    m.movement_date,
    m.movement_type,
    m.manifest_number,
    m.origin_pid,
    m.destination_name,
    m.destination_pid,
    a.owner,
    a.visual_tag,
    a.rfid_tag,
    a.sex,
    ma.carcass_weight_kg,
    ma.price
FROM movements m
JOIN movement_animals ma ON m.movement_id = ma.movement_id
JOIN animals a ON ma.animal_id = a.animal_id
ORDER BY m.movement_date DESC, a.owner ASC, a.visual_tag ASC;

