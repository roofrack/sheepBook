--"Which Ewes Are My Best Producers Over Multiple Years?"
--Because lambings and lambing_offspring link back to animals, 
--you can pull a lifetime report card for every ewe—comparing how
--many lambs she conceived (live + stillborn) versus how many she actually weaned:

SELECT
    ewe.owner,
    ewe.visual_tag AS ewe_tag,
    COUNT(DISTINCT l.lambing_id) AS total_lambings,
    COUNT(lo.animal_id) AS live_lambs_born,
    SUM(l.stillborn_count) AS total_stillborn
FROM animals ewe
JOIN lambings l ON ewe.animal_id = l.ewe_id
LEFT JOIN lambing_offspring lo ON l.lambing_id = lo.lambing_id
WHERE ewe.status = 'active'
GROUP BY ewe.animal_id
ORDER BY live_lambs_born DESC;

