import csv
from datetime import date
import io
import sqlite3
from flask import Blueprint, Response, redirect, render_template, request, url_for
from db import get_db
from scanner import clean_rfid

movements_bp = Blueprint("movements", __name__)

MOVEMENT_LABELS = {
    "abattoir": "Abattoir",
    "sale": "Sale",
    "pasture_out": "Pasture Out",
    "pasture_in": "Pasture In",
    "purchase": "Purchase",
    "death_disposal": "Death Disposal",
}
KG_TO_LBS = 2.20462262


def get_farm_pid(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'premises_id'"
    ).fetchone()
    return (row["value"] or "").strip() if row else ""


def check_withdrawal_block(
    conn: sqlite3.Connection, animal_id: int, movement_date: str
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT t.product_name, t.withdrawal_end_date
        FROM treatment_animals ta
        JOIN treatments t ON ta.treatment_id = t.treatment_id
        WHERE ta.animal_id = ?
          AND t.withdrawal_end_date IS NOT NULL
          AND t.withdrawal_end_date >= ?
        ORDER BY t.withdrawal_end_date DESC
        LIMIT 1
        """,
        (animal_id, movement_date),
    ).fetchone()


# Status an animal must currently have before it can be put on a load.
MOVEMENT_SOURCE_STATUSES = {
    "abattoir": ("active",),
    "sale": ("active",),
    "pasture_out": ("active",),
    "pasture_in": ("off_farm",),
    "purchase": ("off_farm",),
    "death_disposal": ("active", "off_farm"),
}

# Status a load gives its animals while it is the latest movement on the animal.
MOVEMENT_TARGET_STATUS = {
    "abattoir": "processed",
    "sale": "sold",
    "pasture_out": "off_farm",
    "pasture_in": "active",
    "purchase": "active",
    "death_disposal": "deceased",
}

# If the latest movement is removed, what was the animal before that movement?
MOVEMENT_REVERSE_FALLBACK = {
    "pasture_in": "off_farm",
    "purchase": "off_farm",
}


def validate_animal_status(movement: sqlite3.Row, animal: sqlite3.Row) -> str | None:
    """Return a friendly error when an animal is not eligible for this load."""
    allowed = MOVEMENT_SOURCE_STATUSES.get(movement["movement_type"], ())
    if animal["status"] in allowed:
        return None

    label = (
        animal["visual_tag"]
        or animal["rfid_tag"]
        or f"ID #{animal['animal_id']}"
    )
    movement_label = MOVEMENT_LABELS.get(
        movement["movement_type"], movement["movement_type"]
    )
    expected = " or ".join(f"'{status}'" for status in allowed)
    return (
        f"Cannot load {label} ({animal['owner']}) as {movement_label}: "
        f"current status is '{animal['status']}', but {expected} is required."
    )


def movement_drives_status(
    conn: sqlite3.Connection, animal_id: int, movement_type: str, movement_date: str
) -> bool:
    """True when the animal's current status still reflects this movement."""
    target = MOVEMENT_TARGET_STATUS.get(movement_type)
    if not target:
        return False

    animal = conn.execute(
        "SELECT status, death_date FROM animals WHERE animal_id = ?", (animal_id,)
    ).fetchone()
    if not animal or animal["status"] != target:
        return False

    if movement_type == "death_disposal" and animal["death_date"] != movement_date:
        return False
    return True


def recompute_animal_status(
    conn: sqlite3.Connection,
    animal_id: int,
    fallback_status: str = "active",
    clear_death_date: str | None = None,
) -> None:
    """Derive status from the latest remaining movement (or a fallback)."""
    if clear_death_date is not None:
        conn.execute(
            """
            UPDATE animals
            SET death_date = NULL
            WHERE animal_id = ? AND death_date = ?
            """,
            (animal_id, clear_death_date),
        )

    latest = conn.execute(
        """
        SELECT m.movement_type, m.movement_date
        FROM movement_animals ma
        JOIN movements m ON m.movement_id = ma.movement_id
        WHERE ma.animal_id = ?
        ORDER BY m.movement_date DESC, m.movement_id DESC
        LIMIT 1
        """,
        (animal_id,),
    ).fetchone()

    if latest:
        target = MOVEMENT_TARGET_STATUS.get(latest["movement_type"])
        if target == "deceased":
            conn.execute(
                "UPDATE animals SET status = 'deceased', death_date = ? WHERE animal_id = ?",
                (latest["movement_date"], animal_id),
            )
        elif target:
            conn.execute(
                "UPDATE animals SET status = ? WHERE animal_id = ?",
                (target, animal_id),
            )
    else:
        conn.execute(
            "UPDATE animals SET status = ? WHERE animal_id = ?",
            (fallback_status, animal_id),
        )


def fetch_movements_context(
    conn: sqlite3.Connection,
    active_movement_id: int | None = None,
    default_price: str = "",
):
    farm_pid = get_farm_pid(conn)

    destinations = [
        r["destination_name"]
        for r in conn.execute(
            """
            SELECT DISTINCT destination_name
            FROM movements
            WHERE destination_name IS NOT NULL AND TRIM(destination_name) != ''
            ORDER BY destination_name COLLATE NOCASE
            """
        ).fetchall()
    ]

    recent_movements = conn.execute(
        """
        SELECT m.*,
               COUNT(ma.animal_id) AS head_count,
               COALESCE(SUM(ma.price), 0) AS total_price
        FROM movements m
        LEFT JOIN movement_animals ma ON m.movement_id = ma.movement_id
        GROUP BY m.movement_id
        ORDER BY m.movement_date DESC, m.movement_id DESC
        LIMIT 25
        """
    ).fetchall()

    active_movement = None
    manifest_animals = []
    available_animals = []

    if active_movement_id:
        active_movement = conn.execute(
            "SELECT * FROM movements WHERE movement_id = ?", (active_movement_id,)
        ).fetchone()

    if active_movement:
        mid = active_movement["movement_id"]
        mtype = active_movement["movement_type"]
        mdate = active_movement["movement_date"]

        manifest_animals = conn.execute(
            """
            SELECT ma.movement_id, ma.animal_id, ma.price, ma.carcass_weight_kg,
                   ROUND(ma.carcass_weight_kg * ?, 1) AS carcass_weight_lbs,
                   a.owner, a.visual_tag, a.rfid_tag, a.sex, a.status, a.markings
            FROM movement_animals ma
            JOIN animals a ON ma.animal_id = a.animal_id
            WHERE ma.movement_id = ?
            ORDER BY ma.rowid DESC
            """,
            (KG_TO_LBS, mid),
        ).fetchall()

        source_statuses = MOVEMENT_SOURCE_STATUSES.get(mtype, ("active",))
        status_placeholders = ", ".join("?" for _ in source_statuses)
        available_animals = conn.execute(
            f"""
            SELECT a.animal_id, a.owner, a.visual_tag, a.rfid_tag, a.sex, a.markings,
                   (
                       SELECT t.product_name || ' (ends ' || t.withdrawal_end_date || ')'
                       FROM treatment_animals ta
                       JOIN treatments t ON ta.treatment_id = t.treatment_id
                       WHERE ta.animal_id = a.animal_id
                         AND t.withdrawal_end_date IS NOT NULL
                         AND t.withdrawal_end_date >= ?
                       ORDER BY t.withdrawal_end_date DESC
                       LIMIT 1
                   ) AS active_withdrawal
            FROM animals a
            WHERE a.status IN ({status_placeholders})
              AND a.animal_id NOT IN (
                  SELECT animal_id FROM movement_animals WHERE movement_id = ?
              )
            ORDER BY a.owner, a.visual_tag, a.animal_id DESC
            """,
            (mdate, *source_statuses, mid),
        ).fetchall()

    return {
        "farm_pid": farm_pid,
        "destinations": destinations,
        "today": date.today().isoformat(),
        "movement_labels": MOVEMENT_LABELS,
        "recent_movements": recent_movements,
        "active_movement": active_movement,
        "manifest_animals": manifest_animals,
        "available_animals": available_animals,
        "default_price": default_price,
    }


@movements_bp.get("/movements")
def index():
    mid = request.args.get("load_id", type=int)
    default_price = (request.args.get("default_price") or "").strip()
    with get_db() as conn:
        ctx = fetch_movements_context(conn, mid, default_price)
    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg=None,
        **ctx,
    )


@movements_bp.post("/movements")
def create_movement():
    movement_date = (
        request.form.get("movement_date") or date.today().isoformat()
    ).strip()
    movement_type = (request.form.get("movement_type") or "abattoir").strip()
    origin_pid = (request.form.get("origin_pid") or "").strip() or None
    destination_name = (request.form.get("destination_name") or "").strip() or None
    destination_pid = (request.form.get("destination_pid") or "").strip() or None
    manifest_number = (request.form.get("manifest_number") or "").strip() or None
    notes = (request.form.get("notes") or "").strip() or None
    default_price = (request.form.get("default_price") or "").strip()

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO movements (
                movement_date, movement_type, origin_pid,
                destination_name, destination_pid, manifest_number, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                movement_date,
                movement_type,
                origin_pid,
                destination_name,
                destination_pid,
                manifest_number,
                notes,
            ),
        )
        new_id = cur.lastrowid
        conn.commit()
        ctx = fetch_movements_context(conn, new_id, default_price)

    label = MOVEMENT_LABELS.get(movement_type, movement_type)
    dest_txt = f" -> {destination_name}" if destination_name else ""
    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg=f"Started {label} load{dest_txt} ({movement_date}). Scan tags with your HR4 wand now.",
        **ctx,
    )


@movements_bp.post("/movements/<int:movement_id>/scan")
def scan_animal_onto_load(movement_id: int):
    rfid_tag = clean_rfid(request.form.get("rfid"))
    default_price = (request.form.get("default_price") or "").strip()
    price_val = float(default_price) if default_price else None

    error_msg = None
    success_msg = None

    with get_db() as conn:
        movement = conn.execute(
            "SELECT * FROM movements WHERE movement_id = ?", (movement_id,)
        ).fetchone()
        if not movement:
            ctx = fetch_movements_context(conn, None)
            return render_template(
                "movements.html",
                active_tab="movements",
                error_msg="Selected movement load no longer exists.",
                success_msg=None,
                **ctx,
            )

        if not rfid_tag:
            error_msg = "Invalid or empty RFID scan received."
        else:
            animal = conn.execute(
                "SELECT * FROM animals WHERE rfid_tag = ?", (rfid_tag,)
            ).fetchone()
            if not animal:
                error_msg = f"Unregistered RFID tag {rfid_tag} — register this animal in Flock first."
            else:
                label = (
                    animal["visual_tag"]
                    or animal["rfid_tag"]
                    or f"ID #{animal['animal_id']}"
                )
                already = conn.execute(
                    "SELECT 1 FROM movement_animals WHERE movement_id = ? AND animal_id = ?",
                    (movement_id, animal["animal_id"]),
                ).fetchone()
                if already:
                    error_msg = f"{label} ({animal['owner']}) is already on this load."
                else:
                    status_error = validate_animal_status(movement, animal)
                    if status_error:
                        error_msg = status_error
                    else:
                        try:
                            conn.execute(
                                """
                                INSERT INTO movement_animals (movement_id, animal_id, price)
                                VALUES (?, ?, ?)
                                """,
                                (movement_id, animal["animal_id"], price_val),
                            )
                            recompute_animal_status(conn, animal["animal_id"])
                            conn.commit()
                            success_msg = (
                                f"Loaded {label} ({animal['owner']}) onto manifest."
                            )
                        except sqlite3.IntegrityError as exc:
                            if "withdrawal" in str(exc).lower():
                                wd = check_withdrawal_block(
                                    conn, animal["animal_id"], movement["movement_date"]
                                )
                                if wd:
                                    error_msg = (
                                        f"WITHDRAWAL BLOCK: {label} ({animal['owner']}) treated with "
                                        f"{wd['product_name']} — meat withdrawal ends {wd['withdrawal_end_date']}!"
                                    )
                                else:
                                    error_msg = f"WITHDRAWAL BLOCK: {label} is inside an active drug withdrawal period!"
                            else:
                                error_msg = f"Could not load {label}: {exc}"

        ctx = fetch_movements_context(conn, movement_id, default_price)

    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=error_msg,
        success_msg=success_msg,
        **ctx,
    )


@movements_bp.post("/movements/<int:movement_id>/add-animal")
def add_animal_manually(movement_id: int):
    animal_id = request.form.get("animal_id", type=int)
    default_price = (request.form.get("default_price") or "").strip()
    price_raw = (request.form.get("price") or default_price).strip()
    price_val = float(price_raw) if price_raw else None

    error_msg = None
    success_msg = None

    with get_db() as conn:
        movement = conn.execute(
            "SELECT * FROM movements WHERE movement_id = ?", (movement_id,)
        ).fetchone()
        animal = (
            conn.execute(
                "SELECT * FROM animals WHERE animal_id = ?", (animal_id,)
            ).fetchone()
            if animal_id
            else None
        )

        if not movement or not animal:
            error_msg = "Please choose an animal to add to this load."
        else:
            label = (
                animal["visual_tag"]
                or animal["rfid_tag"]
                or f"ID #{animal['animal_id']}"
            )
            already = conn.execute(
                "SELECT 1 FROM movement_animals WHERE movement_id = ? AND animal_id = ?",
                (movement_id, animal_id),
            ).fetchone()
            status_error = validate_animal_status(movement, animal)

            if already:
                error_msg = f"{label} ({animal['owner']}) is already on this load."
            elif status_error:
                error_msg = status_error
            else:
                try:
                    conn.execute(
                        """
                        INSERT INTO movement_animals (movement_id, animal_id, price)
                        VALUES (?, ?, ?)
                        """,
                        (movement_id, animal_id, price_val),
                    )
                    recompute_animal_status(conn, animal_id)
                    conn.commit()
                    success_msg = f"Added {label} ({animal['owner']}) to manifest."
                except sqlite3.IntegrityError as exc:
                    if "withdrawal" in str(exc).lower():
                        wd = check_withdrawal_block(
                            conn, animal_id, movement["movement_date"]
                        )
                        if wd:
                            error_msg = (
                                f"WITHDRAWAL BLOCK: {label} ({animal['owner']}) treated with "
                                f"{wd['product_name']} — meat withdrawal ends {wd['withdrawal_end_date']}!"
                            )
                        else:
                            error_msg = f"WITHDRAWAL BLOCK: {label} is inside an active drug withdrawal period!"
                    else:
                        error_msg = f"Could not add {label}: {exc}"

        ctx = fetch_movements_context(conn, movement_id, default_price)

    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=error_msg,
        success_msg=success_msg,
        **ctx,
    )


@movements_bp.post("/movements/<int:movement_id>/animal/<int:animal_id>/update")
def update_movement_animal(movement_id: int, animal_id: int):
    price_raw = (request.form.get("price") or "").strip()
    lbs_raw = (request.form.get("carcass_weight_lbs") or "").strip()
    default_price = (request.form.get("default_price") or "").strip()

    price_val = float(price_raw) if price_raw else None
    kg_val = round(float(lbs_raw) / KG_TO_LBS, 3) if lbs_raw else None

    with get_db() as conn:
        conn.execute(
            """
            UPDATE movement_animals
            SET price = ?, carcass_weight_kg = ?
            WHERE movement_id = ? AND animal_id = ?
            """,
            (price_val, kg_val, movement_id, animal_id),
        )
        conn.commit()
        ctx = fetch_movements_context(conn, movement_id, default_price)

    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg="Updated manifest entry.",
        **ctx,
    )


@movements_bp.post("/movements/<int:movement_id>/animal/<int:animal_id>/remove")
def remove_movement_animal(movement_id: int, animal_id: int):
    default_price = (request.form.get("default_price") or "").strip()
    with get_db() as conn:
        movement = conn.execute(
            "SELECT movement_type, movement_date FROM movements WHERE movement_id = ?",
            (movement_id,),
        ).fetchone()
        drives_status = bool(movement) and movement_drives_status(
            conn, animal_id, movement["movement_type"], movement["movement_date"]
        )
        conn.execute(
            "DELETE FROM movement_animals WHERE movement_id = ? AND animal_id = ?",
            (movement_id, animal_id),
        )
        if drives_status:
            movement_type = movement["movement_type"]
            recompute_animal_status(
                conn,
                animal_id,
                fallback_status=MOVEMENT_REVERSE_FALLBACK.get(
                    movement_type, "active"
                ),
                clear_death_date=movement["movement_date"]
                if movement_type == "death_disposal"
                else None,
            )
        conn.commit()
        ctx = fetch_movements_context(conn, movement_id, default_price)

    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg="Removed animal from load and restored flock status.",
        **ctx,
    )


@movements_bp.get("/movements/<int:movement_id>/export.csv")
def export_movement_csv(movement_id: int):
    with get_db() as conn:
        movement = conn.execute(
            "SELECT * FROM movements WHERE movement_id = ?", (movement_id,)
        ).fetchone()
        if not movement:
            return redirect(url_for("movements.index"))

        rows = conn.execute(
            """
            SELECT a.rfid_tag, a.visual_tag, a.owner, a.sex, a.breed, a.birth_date,
                   ma.price, ma.carcass_weight_kg
            FROM movement_animals ma
            JOIN animals a ON ma.animal_id = a.animal_id
            WHERE ma.movement_id = ?
            ORDER BY a.owner, a.visual_tag, a.animal_id
            """,
            (movement_id,),
        ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "movement_date",
            "movement_type",
            "manifest_number",
            "origin_pid",
            "destination_name",
            "destination_pid",
            "rfid_tag",
            "visual_tag",
            "owner",
            "sex",
            "breed",
            "birth_date",
            "price",
            "carcass_weight_lbs",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                movement["movement_date"],
                movement["movement_type"],
                movement["manifest_number"] or "",
                movement["origin_pid"] or "",
                movement["destination_name"] or "",
                movement["destination_pid"] or "",
                r["rfid_tag"] or "",
                r["visual_tag"] or "",
                r["owner"],
                r["sex"],
                r["breed"] or "",
                r["birth_date"] or "",
                r["price"] if r["price"] is not None else "",
                round(r["carcass_weight_kg"] * KG_TO_LBS, 1)
                if r["carcass_weight_kg"] is not None
                else "",
            ]
        )

    filename = f"movement_{movement['movement_date']}_{movement['movement_type']}_{movement_id}.csv"
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@movements_bp.post("/movements/<int:movement_id>/delete")
def delete_movement(movement_id: int):
    with get_db() as conn:
        movement = conn.execute(
            "SELECT * FROM movements WHERE movement_id = ?", (movement_id,)
        ).fetchone()
        if not movement:
            ctx = fetch_movements_context(conn, None)
            return render_template(
                "movements.html",
                active_tab="movements",
                error_msg="Load not found or already deleted.",
                success_msg=None,
                **ctx,
            )

        animal_ids = [
            r["animal_id"]
            for r in conn.execute(
                "SELECT animal_id FROM movement_animals WHERE movement_id = ?",
                (movement_id,),
            ).fetchall()
        ]

        movement_type = movement["movement_type"]
        driving_ids = [
            animal_id
            for animal_id in animal_ids
            if movement_drives_status(
                conn, animal_id, movement_type, movement["movement_date"]
            )
        ]
        fallback_status = MOVEMENT_REVERSE_FALLBACK.get(movement_type, "active")
        clear_death_date = (
            movement["movement_date"] if movement_type == "death_disposal" else None
        )

        conn.execute("DELETE FROM movements WHERE movement_id = ?", (movement_id,))
        for animal_id in driving_ids:
            recompute_animal_status(
                conn,
                animal_id,
                fallback_status=fallback_status,
                clear_death_date=clear_death_date,
            )
        conn.commit()
        ctx = fetch_movements_context(conn, None)

    label = MOVEMENT_LABELS.get(movement_type, movement_type)
    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg=(
            f"Deleted {label} load ({movement['movement_date']}). "
            f"Recalculated {len(driving_ids)} animal status(es)."
        ),
        **ctx,
    )


@movements_bp.post("/movements/<int:movement_id>/close")
def close_movement(movement_id: int):
    with get_db() as conn:
        count_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM movement_animals WHERE movement_id = ?",
            (movement_id,),
        ).fetchone()
        if count_row and count_row["cnt"] == 0:
            conn.execute("DELETE FROM movements WHERE movement_id = ?", (movement_id,))
            conn.commit()
    return redirect(url_for("movements.index"))


@movements_bp.post("/movements/<int:movement_id>/update")
def update_movement(movement_id: int):
    movement_date = (request.form.get("movement_date") or "").strip()
    movement_type = (request.form.get("movement_type") or "abattoir").strip()
    origin_pid = (request.form.get("origin_pid") or "").strip() or None
    destination_name = (request.form.get("destination_name") or "").strip() or None
    destination_pid = (request.form.get("destination_pid") or "").strip() or None
    manifest_number = (request.form.get("manifest_number") or "").strip() or None
    notes = (request.form.get("notes") or "").strip() or None
    default_price = (request.form.get("default_price") or "").strip()

    with get_db() as conn:
        old_movement = conn.execute(
            "SELECT movement_type, movement_date FROM movements WHERE movement_id = ?",
            (movement_id,),
        ).fetchone()
        effective_date = movement_date or (
            old_movement["movement_date"] if old_movement else ""
        )

        driving_ids: list[int] = []
        if old_movement:
            driving_ids = [
                row["animal_id"]
                for row in conn.execute(
                    "SELECT animal_id FROM movement_animals WHERE movement_id = ?",
                    (movement_id,),
                ).fetchall()
                if movement_drives_status(
                    conn,
                    row["animal_id"],
                    old_movement["movement_type"],
                    old_movement["movement_date"],
                )
            ]

        conn.execute(
            """
            UPDATE movements
            SET movement_date = COALESCE(NULLIF(?, ''), movement_date),
                movement_type = ?,
                origin_pid = ?,
                destination_name = ?,
                destination_pid = ?,
                manifest_number = ?,
                notes = ?
            WHERE movement_id = ?
            """,
            (
                movement_date,
                movement_type,
                origin_pid,
                destination_name,
                destination_pid,
                manifest_number,
                notes,
                movement_id,
            ),
        )

        if old_movement:
            type_changed = old_movement["movement_type"] != movement_type
            date_changed = old_movement["movement_date"] != effective_date
            clear_death_date = (
                old_movement["movement_date"]
                if old_movement["movement_type"] == "death_disposal"
                and (type_changed or date_changed)
                else None
            )
            for animal_id in driving_ids:
                recompute_animal_status(
                    conn, animal_id, clear_death_date=clear_death_date
                )

        conn.commit()
        ctx = fetch_movements_context(conn, movement_id, default_price)

    return render_template(
        "movements.html",
        active_tab="movements",
        error_msg=None,
        success_msg="Updated load details.",
        **ctx,
    )
