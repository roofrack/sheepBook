import sqlite3
from flask import Blueprint, render_template, request
from db import get_db
from scanner import clean_rfid, format_visual_tag

flock_bp = Blueprint("flock", __name__)


def get_flock_defaults(conn: sqlite3.Connection) -> tuple[str, str]:
    """Read default_owner and default_breed from the settings table."""
    rows = conn.execute(
        "SELECT key, value FROM settings WHERE key IN ('default_owner', 'default_breed')"
    ).fetchall()
    prefs = {r["key"]: r["value"] for r in rows}
    return (prefs.get("default_owner") or "Own", prefs.get("default_breed") or "")


def fetch_animals_and_parents(
    conn: sqlite3.Connection,
    owner_filter: str = "",
    group_filter: str = "active",
    search_q: str = "",
):
    clauses = []
    params = []

    if owner_filter:
        clauses.append("owner = ?")
        params.append(owner_filter)

    if group_filter == "active":
        clauses.append("status = 'active'")
    elif group_filter == "off_farm":
        clauses.append("status = 'off_farm'")
    elif group_filter == "ewes":
        clauses.append("status = 'active' AND sex = 'E'")
    elif group_filter == "rams":
        clauses.append("status = 'active' AND sex = 'R'")
    elif group_filter == "lambs":
        clauses.append("status = 'active' AND birth_date >= date('now', '-365 days')")

    if search_q:
        like = f"%{search_q}%"
        clauses.append(
            "animal_id IN ("
            "SELECT animal_id FROM animals "
            "WHERE upper(coalesce(visual_tag, '')) LIKE upper(?) "
            "OR coalesce(rfid_tag, '') LIKE ? "
            "OR upper(coalesce(markings, '')) LIKE upper(?) "
            "OR upper(coalesce(name, '')) LIKE upper(?)"
            ")"
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    animals = conn.execute(
        f"SELECT * FROM flock_overview {where_sql} ORDER BY owner, visual_tag, animal_id DESC",
        params,
    ).fetchall()

    dams = conn.execute(
        """
        SELECT animal_id, owner, visual_tag, markings
        FROM animals
        WHERE sex = 'E' AND status = 'active'
        ORDER BY owner, visual_tag, animal_id
        """
    ).fetchall()

    sires = conn.execute(
        """
        SELECT animal_id, owner, visual_tag, name
        FROM animals
        WHERE sex = 'R' AND status = 'active'
        ORDER BY owner, visual_tag, animal_id
        """
    ).fetchall()

    default_owner, default_breed = get_flock_defaults(conn)

    db_owners = [
        r["owner"]
        for r in conn.execute(
            "SELECT DISTINCT trim(owner) AS owner FROM animals "
            "WHERE owner IS NOT NULL AND trim(owner) != '' "
            "ORDER BY owner COLLATE NOCASE"
        ).fetchall()
    ]
    owners = list(dict.fromkeys([o for o in [default_owner, *db_owners] if o]))

    starter_breeds = [
        # "Rideau Arcott",
        # "Suffolk",
        # "Dorset",
        # "Texel",
        # "Katahdin",
        # "Dorper",
        # "Cheviot",
        # "Hampshire",
        # "Canadian Arcott",
        "Texel X Il-de-France",
        "Bluefaced Leicester",
        "Charollais",
        "North Country Cheviot",
    ]
    db_breeds = [
        r["breed"]
        for r in conn.execute(
            "SELECT DISTINCT trim(breed) AS breed FROM animals "
            "WHERE breed IS NOT NULL AND trim(breed) != '' "
            "ORDER BY breed COLLATE NOCASE"
        ).fetchall()
    ]
    breeds = list(
        dict.fromkeys([b for b in [default_breed, *db_breeds, *starter_breeds] if b])
    )

    return animals, dams, sires, owners, breeds


@flock_bp.get("/")
def index():
    owner_filter = (request.args.get("owner") or "").strip()
    group_filter = (request.args.get("group") or "active").strip()
    search_q = (request.args.get("q") or "").strip()
    with get_db() as conn:
        animals, dams, sires, owners, breeds = fetch_animals_and_parents(
            conn, owner_filter, group_filter, search_q
        )
        default_owner, default_breed = get_flock_defaults(conn)
    return render_template(
        "flock.html",
        active_tab="flock",
        animals=animals,
        dams=dams,
        sires=sires,
        owners=owners,
        breeds=breeds,
        owner_filter=owner_filter,
        group_filter=group_filter,
        search_q=search_q,
        edit_animal=None,
        scanned_rfid="",
        scan_notice=None,
        default_owner=default_owner,
        default_breed=default_breed,
    )


@flock_bp.get("/animals/new-form")
def new_animal_form():
    with get_db() as conn:
        _, dams, sires, owners, breeds = fetch_animals_and_parents(conn)
        default_owner, default_breed = get_flock_defaults(conn)
    return render_template(
        "_animal_form.html",
        dams=dams,
        sires=sires,
        owners=owners,
        breeds=breeds,
        edit_animal=None,
        scanned_rfid="",
        scan_notice=None,
        default_owner=default_owner,
        default_breed=default_breed,
    )


@flock_bp.get("/animals/<int:animal_id>/edit-form")
def edit_animal_form(animal_id: int):
    with get_db() as conn:
        animal = conn.execute(
            "SELECT * FROM animals WHERE animal_id = ?", (animal_id,)
        ).fetchone()
        _, dams, sires, owners, breeds = fetch_animals_and_parents(conn)
        default_owner, default_breed = get_flock_defaults(conn)
    return render_template(
        "_animal_form.html",
        dams=dams,
        sires=sires,
        owners=owners,
        breeds=breeds,
        edit_animal=animal,
        scanned_rfid="",
        scan_notice="Loaded animal record for editing.",
        default_owner=default_owner,
        default_breed=default_breed,
    )


@flock_bp.get("/animals/scan-rfid")
def scan_rfid_form():
    """Lookup scanned RFID tag: open existing animal for editing, or pre-fill new form."""
    rfid_tag = clean_rfid(request.args.get("rfid"))
    with get_db() as conn:
        _, dams, sires, owners, breeds = fetch_animals_and_parents(conn)
        default_owner, default_breed = get_flock_defaults(conn)
        existing = None
        if rfid_tag:
            existing = conn.execute(
                "SELECT * FROM animals WHERE rfid_tag = ?", (rfid_tag,)
            ).fetchone()

    if existing:
        label = (
            existing["visual_tag"]
            or existing["rfid_tag"]
            or f"ID #{existing['animal_id']}"
        )
        return render_template(
            "_animal_form.html",
            dams=dams,
            sires=sires,
            owners=owners,
            breeds=breeds,
            edit_animal=existing,
            scanned_rfid="",
            scan_notice=f"Loaded {label} ({existing['owner']}, {existing['status']}) — tap Update Animal to save.",
            default_owner=default_owner,
            default_breed=default_breed,
        )

    return render_template(
        "_animal_form.html",
        dams=dams,
        sires=sires,
        owners=owners,
        breeds=breeds,
        edit_animal=None,
        scanned_rfid=rfid_tag or "",
        scan_notice=f"New RFID tag {rfid_tag} scanned — enter Visual Tag & details to save."
        if rfid_tag
        else None,
        default_owner=default_owner,
        default_breed=default_breed,
    )


@flock_bp.get("/animals/search-visual")
def search_visual_tag():
    """Live autocomplete as you type into Visual Tag."""
    raw = (request.args.get("visual_tag") or "").strip()
    if not raw:
        return ""
    owner = (request.args.get("owner") or "").strip()
    formatted = format_visual_tag(raw) or raw.upper()

    with get_db() as conn:
        if owner:
            matches = conn.execute(
                """
                SELECT animal_id, owner, visual_tag, rfid_tag, sex, status, markings
                FROM animals
                WHERE visual_tag IS NOT NULL
                  AND (upper(visual_tag) LIKE ? OR upper(visual_tag) LIKE ?)
                ORDER BY (owner = ?) DESC, (status = 'active') DESC, visual_tag
                LIMIT 8
                """,
                (f"{formatted}%", f"%{raw.upper()}%", owner),
            ).fetchall()
        else:
            matches = conn.execute(
                """
                SELECT animal_id, owner, visual_tag, rfid_tag, sex, status, markings
                FROM animals
                WHERE visual_tag IS NOT NULL
                  AND (upper(visual_tag) LIKE ? OR upper(visual_tag) LIKE ?)
                ORDER BY (status = 'active') DESC, visual_tag
                LIMIT 8
                """,
                (f"{formatted}%", f"%{raw.upper()}%"),
            ).fetchall()

    if not matches:
        return ""

    items = []
    for m in matches:
        tag = m["visual_tag"] or f"#{m['animal_id']}"
        items.append(
            f'<button type="button" class="search-item" '
            f'hx-get="/animals/{m["animal_id"]}/edit-form" '
            f'hx-target="#animal-form-card" hx-swap="innerHTML">'
            f"<strong>{tag}</strong>"
            f"<span>{m['owner']} · {m['sex']} · {m['status']}</span>"
            f"</button>"
        )
    return f'<div class="search-dropdown">{"".join(items)}</div>'


@flock_bp.get("/animals/lookup-visual")
def lookup_visual_tag_enter():
    """Triggered when pressing Enter in Visual Tag: open exact match for editing."""
    raw = (request.args.get("visual_tag") or "").strip()
    owner = (request.args.get("owner") or "").strip()
    formatted = format_visual_tag(raw)

    if not formatted:
        return ("", 204)

    with get_db() as conn:
        _, dams, sires, owners, breeds = fetch_animals_and_parents(conn)
        default_owner, default_breed = get_flock_defaults(conn)
        exact_matches = conn.execute(
            """
            SELECT * FROM animals
            WHERE upper(trim(visual_tag)) = ?
            ORDER BY (owner = ?) DESC, (status = 'active') DESC, animal_id DESC
            """,
            (formatted, owner),
        ).fetchall()

    if exact_matches:
        existing = exact_matches[0]
        label = existing["visual_tag"] or f"ID #{existing['animal_id']}"
        return render_template(
            "_animal_form.html",
            dams=dams,
            sires=sires,
            owners=owners,
            breeds=breeds,
            edit_animal=existing,
            scanned_rfid="",
            scan_notice=f"Loaded {label} ({existing['owner']}, {existing['status']}) — tap Update Animal to save.",
            default_owner=default_owner,
            default_breed=default_breed,
        )

    return ("", 204)


@flock_bp.get("/animals")
def list_animals():
    owner_filter = (request.args.get("owner") or "").strip()
    group_filter = (request.args.get("group") or "active").strip()
    search_q = (request.args.get("q") or "").strip()
    with get_db() as conn:
        animals, _, _, owners, _ = fetch_animals_and_parents(
            conn, owner_filter, group_filter, search_q
        )
    return render_template(
        "_animals_list.html",
        animals=animals,
        owners=owners,
        owner_filter=owner_filter,
        group_filter=group_filter,
        search_q=search_q,
        error_msg=None,
        success_msg=None,
    )


@flock_bp.post("/animals")
def add_animal():
    with get_db() as conn:
        default_owner, default_breed = get_flock_defaults(conn)

    owner = (request.form.get("owner") or default_owner).strip()
    rfid_tag = clean_rfid(request.form.get("rfid_tag"))
    visual_tag = format_visual_tag(request.form.get("visual_tag"))
    markings = (request.form.get("markings") or "").strip() or None
    if not visual_tag and not rfid_tag and not markings:
        with get_db() as conn:
            animals, _, _, owners, _ = fetch_animals_and_parents(conn)
        return render_template(
            "_animals_list.html",
            animals=animals,
            owners=owners,
            owner_filter="",
            group_filter="active",
            search_q="",
            error_msg="Please enter a Visual Tag, RFID Tag, or Markings.",
            success_msg=None,
        )
    name = (request.form.get("name") or "").strip() or None
    sex = (request.form.get("sex") or "").strip()
    status = (request.form.get("status") or "active").strip()
    birth_date = (request.form.get("birth_date") or "").strip() or None
    death_date = (request.form.get("death_date") or "").strip() or None
    cause_of_death = (request.form.get("cause_of_death") or "").strip() or None
    breed = (request.form.get("breed") or "").strip() or None
    dam_id = request.form.get("dam_id") or None
    sire_id = request.form.get("sire_id") or None
    notes = (request.form.get("notes") or "").strip() or None

    if death_date:
        status = "deceased"
    elif status != "deceased":
        cause_of_death = None

    error_msg = None
    success_msg = None

    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO animals (
                    owner, rfid_tag, visual_tag, markings, name,
                    sex, status, birth_date, death_date, cause_of_death,
                    breed, dam_id, sire_id, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    owner,
                    rfid_tag,
                    visual_tag,
                    markings,
                    name,
                    sex,
                    status,
                    birth_date,
                    death_date,
                    cause_of_death,
                    breed,
                    int(dam_id) if dam_id else None,
                    int(sire_id) if sire_id else None,
                    notes,
                ),
            )
            conn.commit()
            label = visual_tag or rfid_tag or markings
            success_msg = f"Saved {label} ({owner})."
        except sqlite3.IntegrityError as exc:
            err = str(exc)
            if "animals.rfid_tag" in err:
                error_msg = (
                    f"RFID tag {rfid_tag} is already assigned to another animal."
                )
            elif "animals.owner, animals.visual_tag" in err:
                error_msg = f"Visual tag '{visual_tag}' is already active under owner '{owner}'."
            elif "CHECK constraint" in err:
                error_msg = "Check failed: enter Visual Tag, RFID Tag, or Markings, and ensure Death Date >= Birth Date."
            else:
                error_msg = f"Database error: {err}"

        animals, dams, sires, owners, breeds = fetch_animals_and_parents(conn)

    reset_form_html = ""
    if not error_msg:
        blank_form = render_template(
            "_animal_form.html",
            dams=dams,
            sires=sires,
            owners=owners,
            breeds=breeds,
            edit_animal=None,
            scanned_rfid="",
            scan_notice=None,
            success_msg=success_msg,
            default_owner=default_owner,
            default_breed=default_breed,
        )
        reset_form_html = (
            f'<div id="animal-form-card" hx-swap-oob="innerHTML">{blank_form}</div>'
        )

    list_html = render_template(
        "_animals_list.html",
        animals=animals,
        owners=owners,
        owner_filter="",
        group_filter="active",
        search_q="",
        error_msg=error_msg,
        success_msg=success_msg,
    )
    return list_html + reset_form_html


@flock_bp.post("/animals/<int:animal_id>/edit")
def update_animal(animal_id: int):
    with get_db() as conn:
        default_owner, default_breed = get_flock_defaults(conn)

    owner = (request.form.get("owner") or default_owner).strip()
    rfid_tag = clean_rfid(request.form.get("rfid_tag"))
    visual_tag = format_visual_tag(request.form.get("visual_tag"))
    markings = (request.form.get("markings") or "").strip() or None
    if not visual_tag and not rfid_tag and not markings:
        with get_db() as conn:
            animals, _, _, owners, _ = fetch_animals_and_parents(conn)
        return render_template(
            "_animals_list.html",
            animals=animals,
            owners=owners,
            owner_filter="",
            group_filter="active",
            search_q="",
            error_msg="Please enter a Visual Tag, RFID Tag, or Markings.",
            success_msg=None,
        )
    name = (request.form.get("name") or "").strip() or None
    sex = (request.form.get("sex") or "").strip()
    status = (request.form.get("status") or "active").strip()
    birth_date = (request.form.get("birth_date") or "").strip() or None
    death_date = (request.form.get("death_date") or "").strip() or None
    cause_of_death = (request.form.get("cause_of_death") or "").strip() or None
    breed = (request.form.get("breed") or "").strip() or None
    dam_id = request.form.get("dam_id") or None
    sire_id = request.form.get("sire_id") or None
    notes = (request.form.get("notes") or "").strip() or None

    if death_date:
        status = "deceased"
    elif status != "deceased":
        cause_of_death = None

    error_msg = None
    success_msg = None

    with get_db() as conn:
        try:
            current = conn.execute(
                "SELECT * FROM animals WHERE animal_id = ?", (animal_id,)
            ).fetchone()

            new_vals = (
                owner,
                rfid_tag,
                visual_tag,
                markings,
                name,
                sex,
                status,
                birth_date,
                death_date,
                cause_of_death,
                breed,
                int(dam_id) if dam_id else None,
                int(sire_id) if sire_id else None,
                notes,
            )
            old_vals = (
                (
                    (current["owner"] or "").strip(),
                    clean_rfid(current["rfid_tag"]),
                    format_visual_tag(current["visual_tag"]),
                    (current["markings"] or "").strip() or None,
                    (current["name"] or "").strip() or None,
                    current["sex"],
                    current["status"],
                    current["birth_date"] or None,
                    current["death_date"] or None,
                    (current["cause_of_death"] or "").strip() or None,
                    (current["breed"] or "").strip() or None,
                    current["dam_id"],
                    current["sire_id"],
                    (current["notes"] or "").strip() or None,
                )
                if current
                else ()
            )

            label = visual_tag or rfid_tag or markings or f"ID #{animal_id}"

            if current and new_vals == old_vals:
                success_msg = f"No changes made to {label} ({owner})."
            else:
                conn.execute(
                    """
                    UPDATE animals
                    SET owner = ?, rfid_tag = ?, visual_tag = ?, markings = ?, name = ?,
                        sex = ?, status = ?, birth_date = ?, death_date = ?, cause_of_death = ?,
                        breed = ?, dam_id = ?, sire_id = ?, notes = ?
                    WHERE animal_id = ?
                    """,
                    (*new_vals, animal_id),
                )
                conn.commit()
                success_msg = f"Updated {label} ({owner})."
        except sqlite3.IntegrityError as exc:
            err = str(exc)
            if "animals.rfid_tag" in err:
                error_msg = (
                    f"RFID tag {rfid_tag} is already assigned to another animal."
                )
            elif "animals.owner, animals.visual_tag" in err:
                error_msg = f"Visual tag '{visual_tag}' is already active under owner '{owner}'."
            elif "CHECK constraint" in err:
                error_msg = "Check failed: ensure Death Date is on or after Birth Date (YYYY-MM-DD)."
            else:
                error_msg = f"Database error: {err}"

        animals, dams, sires, owners, breeds = fetch_animals_and_parents(conn)

    blank_form = render_template(
        "_animal_form.html",
        dams=dams,
        sires=sires,
        owners=owners,
        breeds=breeds,
        edit_animal=None,
        scanned_rfid="",
        scan_notice=None,
        success_msg=success_msg,
        default_owner=default_owner,
        default_breed=default_breed,
    )

    reset_form_html = (
        f'<div id="animal-form-card" hx-swap-oob="innerHTML">{blank_form}</div>'
    )

    list_html = render_template(
        "_animals_list.html",
        animals=animals,
        owners=owners,
        owner_filter="",
        group_filter="active",
        search_q="",
        error_msg=error_msg,
        success_msg=success_msg,
    )
    return list_html + reset_form_html
