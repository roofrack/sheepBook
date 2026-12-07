import logging
import os
import threading
import time
from flask import Flask
from waitress import serve
from db import init_db, auto_backup_db
from scanner import scanner_bp, scanner_background_worker, scan_lock, latest_scan
from routes.flock import flock_bp
from routes.settings import settings_bp
from routes.movements import movements_bp

app = Flask(__name__)
app.register_blueprint(scanner_bp)
app.register_blueprint(flock_bp)
app.register_blueprint(settings_bp)
app.register_blueprint(movements_bp)


@app.context_processor
def inject_scanner_status():
    """Make live reader connection status & name available to every template."""
    with scan_lock:
        return {
            "scanner_connected": latest_scan["connected"],
            "scanner_name": latest_scan["device_name"],
        }


def backup_background_worker() -> None:
    """Checks once an hour and saves a new daily backup whenever the date rolls over."""
    while True:
        try:
            auto_backup_db(keep_days=14)
        except Exception as exc:
            print(f"[BACKUP] Warning: {exc}")
        time.sleep(3600)


if __name__ == "__main__":
    init_db()
    threading.Thread(target=scanner_background_worker, daemon=True).start()
    threading.Thread(target=backup_background_worker, daemon=True).start()

    is_debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    if is_debug:
        app.run(
            host="0.0.0.0", port=5000, debug=True, use_reloader=False, threaded=True
        )
    else:
        logging.getLogger("waitress").setLevel(logging.ERROR)
        print("sheepBook running on Waitress -> http://0.0.0")
        try:
            serve(app, host="0.0.0.0", port=5000, threads=32, channel_timeout=30)
        except KeyboardInterrupt:
            print("\nsheepBook stopped.")
