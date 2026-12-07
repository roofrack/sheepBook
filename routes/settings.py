import os
import sqlite3
from datetime import date
from flask import Blueprint, render_template, request, send_file
from db import get_db

settings_bp = Blueprint("settings", __name__)


def load_settings_context(conn: sqlite3.Connection) -> dict:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    prefs = {r["key"]: r["value"] for r in rows}

    medications = conn.execute(
        "SELECT * FROM medications ORDER BY name COLLATE NOCASE"
    ).fetchall()

    return {
        "default_owner": prefs.get("default_owner", "Own"),
        "default_breed": prefs.get("default_breed", ""),
        "weight_unit": prefs.get("weight_unit", "kg"),
        "premises_id": prefs.get("premises_id", ""),
        "medications": medications,
    }


@settings_bp.get("/settings")
def settings_page():
    with get_db() as conn:
        ctx = load_settings_context(conn)
    return render_template("settings.html", active_tab="settings", **ctx)


@settings_bp.post("/settings/preferences")
def save_preferences():
    default_owner = (request.form.get("default_owner") or "").strip() or "Own"
    default_breed = (request.form.get("default_breed") or "").strip()
    weight_unit = (request.form.get("weight_unit") or "kg").strip()
    premises_id = (request.form.get("premises_id") or "").strip().upper()
    if weight_unit not in ("kg", "lbs"):
        weight_unit = "kg"

    with get_db() as conn:
        for k, v in (
            ("default_owner", default_owner),
            ("default_breed", default_breed),
            ("weight_unit", weight_unit),
            ("premises_id", premises_id),
        ):
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (k, v),
            )
        conn.commit()

    return '<div class="alert-ok" id="pref-toast">Farm preferences saved.</div>'


@settings_bp.post("/settings/medications")
def add_medication():
    name = (request.form.get("name") or "").strip()
    active_ingredient = (request.form.get("active_ingredient") or "").strip() or None
    raw_days = (request.form.get("default_withdrawal_days") or "0").strip()
    notes = (request.form.get("notes") or "").strip() or None

    error_msg = None
    success_msg = None

    if not name:
        error_msg = "Medication name is required."
    else:
        try:
            wd_days = max(0, int(raw_days))
        except ValueError:
            wd_days = 0

        with get_db() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO medications (name, active_ingredient, default_withdrawal_days, notes)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, active_ingredient, wd_days, notes),
                )
                conn.commit()
                success_msg = f"Added {name} ({wd_days}d meat withdrawal)."
            except sqlite3.IntegrityError:
                error_msg = f"'{name}' is already in your medications list."

    with get_db() as conn:
        meds = conn.execute(
            "SELECT * FROM medications ORDER BY name COLLATE NOCASE"
        ).fetchall()

    return render_template(
        "_settings_meds.html",
        medications=meds,
        error_msg=error_msg,
        success_msg=success_msg,
    )


@settings_bp.post("/settings/medications/<int:medication_id>/delete")
def delete_medication(medication_id: int):
    with get_db() as conn:
        conn.execute(
            "DELETE FROM medications WHERE medication_id = ?", (medication_id,)
        )
        conn.commit()
        meds = conn.execute(
            "SELECT * FROM medications ORDER BY name COLLATE NOCASE"
        ).fetchall()

    return render_template(
        "_settings_meds.html",
        medications=meds,
        error_msg=None,
        success_msg="Medication removed.",
    )


@settings_bp.get("/settings/backup")
def download_backup():
    db_path = os.path.abspath("flock.db")
    filename = f"sheepBook_backup_{date.today().isoformat()}.db"
    return send_file(db_path, as_attachment=True, download_name=filename)
