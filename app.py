import os
import threading
from flask import Flask
from db import init_db
from scanner import scanner_bp, scanner_background_worker, scan_lock, latest_scan
from routes.flock import flock_bp
from routes.settings import settings_bp

app = Flask(__name__)
app.register_blueprint(scanner_bp)
app.register_blueprint(flock_bp)
app.register_blueprint(settings_bp)


@app.context_processor
def inject_scanner_status():
    """Make live reader connection status & name available to every template."""
    with scan_lock:
        return {
            "scanner_connected": latest_scan["connected"],
            "scanner_name": latest_scan["device_name"],
        }


if __name__ == "__main__":
    init_db()
    threading.Thread(target=scanner_background_worker, daemon=True).start()
    # is_debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    is_debug = True
    # app.run(host="0.0.0.0", port=5000, debug=is_debug, use_reloader=False)
    app.run(
        host="0.0.0.0", port=5000, debug=is_debug, use_reloader=False, threaded=True
    )
