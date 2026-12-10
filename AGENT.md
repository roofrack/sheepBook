# Project Context & Architecture
- **App Type:** Local-network web application accessed concurrently by ~3 mobile devices (phones/tablets) over LAN/Wi-Fi.
- **Stack:** Python 3, Flask, SQLite (`sqlite3` standard library—no ORM), and HTMX + Jinja2 templates.
- **Environment:** Pi runs inside a rootless Podman container (`/workspace`). The user runs Neovim and `git` on the host machine.

# Hard Guardrails
- **`git` commands** (`git status`, `git diff`) Are ok but not add commit push etc
- **NEVER delete or overwrite `.db` / `.sqlite` database files** without explicit user confirmation.
- **Keep dependencies minimal:** Prefer Python standard library, Flask, and lightweight HTMX patterns over heavy JS build tools or external CDNs (local network clients may not always have reliable internet access—keep JS/CSS assets local in `static/`).

# SQLite Rules (Concurrency & Reliability for 3 Devices)
- **Always use parameterized queries (`?`)**—never use f-strings or string concatenation in SQL.
- **Connection configuration:** Every SQLite connection must enable:
  - `PRAGMA journal_mode = WAL;` (prevents `database is locked` errors when 3 devices read/write simultaneously)
  - `PRAGMA busy_timeout = 5000;` (waits up to 5s on concurrent writes instead of failing immediately)
  - `PRAGMA foreign_keys = ON;`
  - `conn.row_factory = sqlite3.Row`
- **Lifecycle:** Manage connections cleanly per request via `flask.g` and close them in `@app.teardown_appcontext`.

# Flask & HTMX Conventions
- **Dual-mode routes:** Check `request.headers.get("HX-Request") == "true"` when a route serves both direct page loads and HTMX updates—return small HTML partial templates (`templates/partials/...`) for HTMX requests and full page layouts for standard browser requests.
- **HTTP Status Codes & Swaps:** Return appropriate status codes (`400`, `404`, `422`) and use `HX-Trigger` or `hx-swap-oob` for clean UI feedback (toasts, counters, list updates) without full page reloads.
- **Local LAN Binding:** Remember the app binds to `0.0.0.0` for LAN access across phones/tablets—validate all form inputs and never leave `debug=True` enabled in production/LAN runtime scripts.

# Mobile UI / Touch Guidelines (Phones & Tablets)
- Design templates mobile-first with responsive layouts that work cleanly on both narrow phone screens and wider tablet viewports.
- Keep tap targets large (`min-height: 44px` on buttons, inputs, and interactive rows) for reliable touch interaction.
- Use HTMX loading indicators (`hx-indicator` / `htmx-request` CSS transitions) so mobile users get immediate visual feedback over Wi-Fi.

# Workflow & Verification
- Before making multi-file changes, briefly outline the plan and affected files.
- After editing Python routes or SQL queries, verify syntax and run tests using Flask's `test_client()` or `pytest` via `bash`.

