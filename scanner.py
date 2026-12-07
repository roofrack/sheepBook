import json
import re
import socket
import subprocess
import threading
import time
from flask import Blueprint, Response

scanner_bp = Blueprint("scanner", __name__)

RFCOMM_CHANNEL = 1
KNOWN_READER_KEYWORDS = (
    "hr4",
    "hr5",
    "gallagher",
    "allflex",
    "rs420",
    "lpr",
    "tru-test",
    "trutest",
    "xrs",
    "srs",
    "datamars",
    "gesreader",
    "shearwell",
    "rfid",
    "eid",
    "reader",
    "wand",
)
FRIENDLY_NAMES = {
    "hr4": "Gallagher HR4",
    "hr5": "Gallagher HR5",
    "rs420": "Allflex RS420",
    "lpr": "Allflex LPR",
    "xrs2": "Tru-Test XRS2",
    "srs2": "Tru-Test SRS2",
    "gesreader": "Datamars Gesreader",
}

scan_lock = threading.Lock()
latest_scan = {"seq": 0, "tag": "", "connected": False, "device_name": ""}


def clean_rfid(raw: str | None) -> str | None:
    """Strip country prefixes ('CA', '982', spaces, CR/LF) and keep digits."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    return digits or None


def format_visual_tag(raw: str | None) -> str | None:
    """Normalize visual tags: digits first, uppercase letters second (e.g., 'y42' -> '42Y')."""
    if not raw:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw).upper()
    if not cleaned:
        return None
    digits = "".join(re.findall(r"\d+", cleaned))
    letters = "".join(re.findall(r"[A-Z]+", cleaned))
    return f"{digits}{letters}"


def find_paired_readers() -> list[tuple[str, str]]:
    """Return [(mac_address, friendly_name), ...] for any paired Bluetooth EID scanners."""
    try:
        out = subprocess.check_output(
            ["bluetoothctl", "devices", "Paired"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
    except Exception:
        return []

    readers = []
    for line in out.splitlines():
        match = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
        if match:
            mac, raw_name = match.group(1), match.group(2).strip()
            lower = raw_name.lower()
            if any(kw in lower for kw in KNOWN_READER_KEYWORDS):
                friendly = next(
                    (label for code, label in FRIENDLY_NAMES.items() if code in lower),
                    raw_name,
                )
                readers.append((mac, friendly))
    return readers


def scanner_background_worker() -> None:
    """Auto-discovers and connects to whichever paired EID reader is turned on."""
    announced_waiting = False

    while True:
        readers = find_paired_readers()
        if not readers:
            if not announced_waiting:
                print("[SCANNER] No paired RFID reader found — waiting quietly...")
                announced_waiting = True
            time.sleep(5)
            continue

        connected_any = False
        for mac, name in readers:
            sock = socket.socket(
                socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
            )
            try:
                sock.connect((mac, RFCOMM_CHANNEL))
                connected_any = True
                announced_waiting = False
                with scan_lock:
                    latest_scan["connected"] = True
                    latest_scan["device_name"] = name
                print(f"[SCANNER] Connected to {name} ({mac})!")

                buffer = ""
                while True:
                    chunk = sock.recv(1024)
                    if not chunk:
                        raise ConnectionResetError(f"{name} disconnected")

                    buffer += chunk.decode("ascii", errors="ignore")

                    while "\n" in buffer or "\r" in buffer:
                        line, buffer = re.split(r"[\r\n]+", buffer, maxsplit=1)
                        digits = clean_rfid(line)
                        if digits:
                            print(f"[{name} SCANNED] {digits}")
                            with scan_lock:
                                latest_scan["seq"] += 1
                                latest_scan["tag"] = digits

            except OSError:
                with scan_lock:
                    latest_scan["connected"] = False
                    latest_scan["device_name"] = ""
            finally:
                sock.close()

        if not connected_any:
            if not announced_waiting:
                print("[SCANNER] Reader offline — waiting quietly in background...")
                announced_waiting = True
            time.sleep(4)


@scanner_bp.get("/health")
def health_check():
    """Lightweight 0-DB health check for the browser offline monitor."""
    return ("ok", 200)


@scanner_bp.get("/scanner-stream")
def scanner_stream():
    """Server-Sent Events (SSE) stream: pushes reader status & scans immediately."""

    def event_stream():
        with scan_lock:
            last_seq = latest_scan["seq"]
            last_conn = latest_scan["connected"]
            last_name = latest_scan["device_name"]

        yield f"data: {json.dumps({'type': 'status', 'connected': last_conn, 'device_name': last_name})}\n\n"

        last_ping = time.monotonic()
        try:
            while True:
                time.sleep(0.1)
                with scan_lock:
                    seq = latest_scan["seq"]
                    tag = latest_scan["tag"]
                    conn = latest_scan["connected"]
                    name = latest_scan["device_name"]

                if conn != last_conn or name != last_name:
                    last_conn = conn
                    last_name = name
                    last_ping = time.monotonic()
                    yield f"data: {json.dumps({'type': 'status', 'connected': conn, 'device_name': name})}\n\n"

                elif seq > last_seq and tag:
                    last_seq = seq
                    last_ping = time.monotonic()
                    yield f"data: {json.dumps({'type': 'scan', 'tag': tag, 'connected': conn, 'device_name': name})}\n\n"

                elif time.monotonic() - last_ping >= 2.0:
                    last_ping = time.monotonic()
                    yield ": ping\n\n"
        except (GeneratorExit, BrokenPipeError, ConnectionResetError):
            return

    return Response(
        event_stream(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
