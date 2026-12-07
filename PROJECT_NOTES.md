# sheepBook_v1 Status
- Stack: Python 3.14, Flask, Waitress (threads=32), SQLite (flock.db), HTMX, Gallagher HR4 Bluetooth RFCOMM scanner
- Completed Modules:
  1. Flock (`routes/flock.py`, `templates/flock.html`)
  2. Settings (`routes/settings.py`, `templates/settings.html` — includes Farm Premises ID `premises_id` and medications)
  3. Movements (`routes/movements.py`, `templates/movements.html` — chute scanning, `lbs` carcass weights, drug-withdrawal blocks, CSV export, edit/delete load)
- Remaining Tabs to Build:
  1. Lambing (`routes/lambing.py`, `templates/lambing.html`)
  2. Weights (`routes/weights.py`, `templates/weights.html`)
  3. Treatments (`routes/treatments.py`, `templates/treatments.html`)
