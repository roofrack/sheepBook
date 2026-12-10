# sheepBook v1 — Audit (condensed)

Read-only review of `app.py`, `db.py`, `scanner.py`, `routes/*.py`, `schema.sql`, `templates/*`, `static/`, `utils/`, `sql/`. No code was changed.

**Verdict:** solid data layer and safe SQL, but the app is *wide open* (no auth, no CSRF, one XSS hole) and has two reliability landmines (connection leak, SSE thread starvation).

| Severity | Count | Theme |
|---|---|---|
| Critical | 2 | Anyone on the network can read/delete everything; stored XSS |
| High | 10 | CSRF, DB leaks, scanner/SSE stalls, compliance bypasses |
| Medium | 14 | 500s on bad input, no error feedback, duplicated logic |
| Low | 15 | Dead files, no tests, polish |

---

## Critical

**1. No authentication anywhere — bound to `0.0.0.0`**
`app.py:11-17,54`
Every route (including `POST /movements/<id>/delete` and `GET /settings/backup`) is open to anyone who can reach port 5000 — i.e. anyone on the hotspot. The whole flock DB is readable and destructible.
→ Add a `before_request` PIN/token gate (cookie + `hmac.compare_digest`), set `SECRET_KEY` + `SESSION_COOKIE_HTTPONLY/SAMESITE`, and bind only the hotspot interface.

**2. Stored XSS in the visual-tag dropdown**
`routes/flock.py:279-288`
```python
f"<span>{m['owner']} · {m['sex']} · {m['status']}</span>"   # line 286
```
`owner` is free text and this HTML is hand-built, so no autoescaping. An owner named `<img src=x onerror=...>` runs in the app origin (can silently delete loads).
→ Render a real Jinja partial (`_search_results.html`) so `{{ }}` escapes it; add a CSP header.

---

## High

| # | File & line | Problem | Fix |
|---|---|---|---|
| H1 | all POST routes, all `hx-post` | **No CSRF.** A malicious page can form-post to `/movements/4/delete` from the same browser. | `<body hx-headers='{"X-CSRF-Token": "{{ token }}"}'>` + reject unsafe methods without a matching token/`Origin`. |
| H2 | `db.py:11-17` + ~22 `with get_db()` calls | **Connections never closed.** `with sqlite3.connect()` commits but does not close → "too many open files" after hours of use. | Cache on `flask.g`, add `@app.teardown_appcontext(close_db)`. |
| H3 | `scanner.py:156-199`, `app.py:54` | **SSE holds one Waitress thread per open tab forever** (32 max). Extra: 10 wakeups/sec/client. | Poll `/scanner/state?since=seq` every 2–3 s, or run SSE in its own process. |
| H4 | `db.py:14` | `PRAGMA journal_mode=WAL` on **every** connect can return `database is locked` → random 500s. | Set WAL once in `init_db()`; keep `busy_timeout`/`foreign_keys` per connection. |
| H5 | `movements.py:209,297,364-365`; `flock.py:417-418,531-532` | Raw `float()`/`int()` on form data → `ValueError` → 500. A `$12.50` default price kills the next wand scan. | `parse_money`/`parse_int` helpers returning HTTP 400. |
| H6 | `scanner.py:45-51` | `clean_rfid` keeps the `982…` prefix its docstring says it strips → 18 digits vs schema's 15 → every scan rejected. | `return re.sub(r"\D","",raw)[-15:] or None` + test with real payloads. |
| H7 | `movements.py:533-548`, `391-419` | **Blanket `status='active'` restore** resurrects deceased/culled animals; `remove_movement_animal` restores even for animals not on the load. | Snapshot `prev_status` on insert; restore from it; verify membership. |
| H8 | `movements.py:576-615` | `movement_type` editable **after** animals are loaded → withdrawal trigger already ran → shipment block bypassed. | Reject type changes when the load has animals (409) or re-validate all. |
| H9 | `app.py:45-50`, `utils/debug-python-server.sh:12` | `debug=True` on `0.0.0.0` → Werkzeug console reachable on the LAN; tracebacks in browser. | Bind debug to `127.0.0.1`. |
| H10 | `settings.py:126-130` | DB download via **GET**, path from CWD (`abspath("flock.db")` ≠ `db.BASE_DIR`), copy may miss WAL pages. | POST + `db.DB_PATH` + `conn.backup()` + 404 if missing. |

---

## Medium

| # | File & line | Problem | Fix |
|---|---|---|---|
| M1 | `flock.py:169-189`, `513-585` | Unknown id renders a blank Add form; `update_animal` on a missing id still says "Updated …". | `abort(404)`; check `rowcount`. |
| M2 | `flock.py:436,584`; `movements.py:271,338` | Raw SQLite errors shown to users (`CHECK constraint failed: animals`). | Map to friendly text, log the exception. |
| M3 | many | Business failures return **200**. | 400/422 validation, 404 unknown, 409 duplicate/withdrawal. |
| M4 | `flock.py:353-616`; `movements.html` | No `HX-Request` branching (browser posts get bare fragments); movements forms lack PRG. | Redirect full-page requests; use `hx-post` + targets. |
| M5 | `base.html:128-131` | Only `htmx:sendError` handled → a 500 leaves the old DOM with **no "not saved" warning**. | Add `htmx:responseError` banner. |
| M6 | `flock.py:442-470,588-615` | Saving resets filters while the filter UI still shows them. | Pass filters through / `hx-include`. |
| M7 | `_animals_list.html:5-14`, `_animal_form.html:6-13`, `movements.html:13-25`, `flock.py:456,603` | Reused `#save-toast`/`#top-save-msg` ids + stale timers delete the *new* toast; two `#animal-form-card` exist briefly during OOB swap. | Unique toast ids or one `HX-Trigger` listener. |
| M8 | `movements.py:171-201,577-612` | Bad date/type → unhandled `IntegrityError` → 500. | Validate with `date.fromisoformat` + `MOVEMENT_LABELS`; catch. |
| M9 | `db.py:20-25` | `CREATE … IF NOT EXISTS` can never evolve a live DB. | `PRAGMA user_version` + numbered migrations. |
| M10 | `sql/views.sql`, `sql/schema.sql` | Views (`active_withdrawals`, `lamb_growth_adg`, …) exist only in `sql/views.sql`, which is **never executed**; schema duplicated. | Delete `sql/schema.sql`; apply views in `init_db()`. |
| M11 | `flock.py:353-470` vs `473-616`; `breeds-for-flock` | ~90 duplicated lines of animal parsing/validation; breed list also duplicated. | Extract `parse_animal_form()` / `upsert_animal()`. |
| M12 | `flock.html:63-71` vs `scanner.py:53-62` | Client keeps `-`/`_`, server strips them (`2026-042` → `2026042`) → printed tag ≠ stored tag. | One canonical format on both sides. |
| M13 | `schema.sql:36-44,244-262` | `tag_history` stores only *old* tags (no new values); `localtime` here vs UTC elsewhere. | Add `new_*` columns; one time base. |
| M14 | `schema.sql:7` | `rfid_tag UNIQUE` prevents reusing a tag from a dead animal. | Partial unique index excluding `deceased`/`processed`. |
| M15 | `flock.py:41` vs `schema.sql:186-190` | `date('now')` (UTC) mixed with `date('now','localtime')` → off-by-one-day lamb/withdrawal results. | Single `local_today()` helper. |
| M16 | `app.py:41-56` | `init_db()` + workers only run under `__main__`; `flask run`/`waitress-serve` gives an empty DB and no scanner. | `create_app()` factory. |
| M17 | `scanner.py:67-76,136-139`; `base.html:117-124` | Bare `except`/`catch {}` hide real failures; waitress logger forced to ERROR. | Log with the exception, keep UI messages friendly. |
| M18 | `scanner.py:107-109`, `97-103` | `socket()` outside the `try` → worker thread dies silently without Bluetooth; `connected` never cleared when no readers. | Wrap loop body; reset status on the empty branch. |

---

## Low / Cleanup

| # | File & line | Issue |
|---|---|---|
| L1 | `app.py:52` | Printed URL truncated: `http://0.0.0` |
| L2 | `utils/ArchFlaskWifi.sh:11` | Hardcoded hotspot password `password1234` |
| L3 | `utils/backup_database.sh:6-7` | Comment says `HHMMSS`, code only dates → same-day overwrite |
| L4 | repo root | Dead files: `base.html.bak`, `backup_2026-12-06.db`, `breeds-for-flock`, `sql/*`, dangling `run.sh` symlink, duplicate `utils/*server.sh` |
| L5 | repo root | No `requirements.txt` / `pyproject.toml` |
| L6 | `flock.html:120-160` | Enter always `preventDefault`ed in `#animal-form` → no keyboard submit |
| L7 | `_animal_form.html:16` | Error branch of `add_animal` returns no OOB form → error only shows in the list |
| L8 | `flock.py:299,329` | `("",204)` vs `""` (200) for empty lookups — inconsistent |
| L9 | `base.html:113-116` | Bluetooth device name injected via `innerHTML` (XSS via paired device name) |
| L10 | `_animals_list.html:5-14` | Inline `<script>`/`setTimeout` in partials; prefer `HX-Trigger` |
| L11 | `static/base.css` (723 lines) | No `:root` tokens, heavy inline `style=` in templates |
| L12 | — | **No tests at all** (no `pytest`, no `test_client()`) |
| L13 | `app.py:53` | Waitress logger pinned to ERROR, hiding warnings |
| L14 | `movements.html:158` | Stray leading space before a comment |
| L15 | `documentation/schema.md` | Describes a different schema than `schema.sql` |

---

## Already good (don't regress)

- **All values parameterized.** The only dynamic SQL is fixed clauses / `?,?,?` expansion — no injection path.
- Autoescaping everywhere; no `|safe`, no `Markup` (issue #2 is the sole bypass).
- `STRICT` tables, `CHECK` constraints, FK `ON DELETE`, WAL, `busy_timeout`, `foreign_keys=ON`.
- Domain rules in triggers (withdrawal block, status transitions, tag audit) — right layer for compliance.
- Indexes cover FKs and hot filters; no N+1 in read paths.
- HTMX details done right: `hx-swap-oob` form reset, `hx-disabled-elt` double-tap lock, `hx-include`, `htmx.process()`.
- `.gitignore` covers `.env`, `*.db`, `.venv`, `__pycache__`.

---

## Top 5 next steps

1. **Lock the door** — PIN/token gate, CSRF token, `/settings/backup` → POST with `conn.backup()`, debug bound to localhost. *(Critical 1, H1, H9, H10)*
2. **Fix the XSS** — Jinja partial for `/animals/search-visual`, `textContent` for device name, CSP header. *(Critical 2, L9)*
3. **Fix DB lifecycle** — `g`-scoped connection + `teardown_appcontext`, WAL once in `init_db()`, one transaction per route. *(H2, H4, M16)*
4. **Harden input + reader** — `parse_money/int` → 400, `clean_rfid` last-15-digits, 404 unknown ids, freeze `movement_type`, `prev_status` snapshot. *(H5, H6, H7, H8, M1, M8)*
5. **Make failures visible + add tests** — poll instead of SSE, real status codes, `htmx:responseError` banner, keep filters, `tests/test_app.py` (create/update, withdrawal 409, scan round-trip, 404, `clean_rfid` regression). *(H3, M3, M5, M6, L12)*
