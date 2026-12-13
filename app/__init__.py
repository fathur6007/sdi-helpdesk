"""Aplikasi Helpdesk Fasilitas (Final Project SDI, tema 5)."""
import sqlite3
import time

from flask import Flask, g, jsonify, redirect, render_template, request, url_for

from .config import Config
from .db import ALLOWED_TRANSITIONS, CATEGORIES, STATUSES, connect, init_db, now_iso
from .observability import EXCLUDED_ROUTES, Metrics, log_json, new_request_id, span

BUSINESS_PREFIXES = ("/api/tickets", "/api/summary", "/tickets", "/summary")


class ValidationError(Exception):
    pass


class BusinessRuleError(Exception):
    pass


def validate_ticket(data):
    """Validasi input tiket baru. Mengembalikan dict bersih atau melempar ValidationError."""
    errors = []
    title = (data.get("title") or "").strip()
    location = (data.get("location") or "").strip()
    category = (data.get("category") or "").strip().lower()
    reporter = (data.get("reporter") or "").strip()
    if not (5 <= len(title) <= 120):
        errors.append("Judul wajib diisi, 5-120 karakter")
    if not (2 <= len(location) <= 80):
        errors.append("Lokasi wajib diisi, 2-80 karakter")
    if category not in CATEGORIES:
        errors.append(f"Kategori harus salah satu dari: {', '.join(CATEGORIES)}")
    if not (2 <= len(reporter) <= 60):
        errors.append("Nama pelapor wajib diisi, 2-60 karakter")
    if errors:
        raise ValidationError("; ".join(errors))
    return {"title": title, "location": location, "category": category, "reporter": reporter}


def create_app(overrides=None):
    cfg = Config(overrides)
    app = Flask(__name__)
    app.config["SECRET_KEY"] = cfg.SECRET_KEY
    app.cfg = cfg
    app.metrics = Metrics()
    init_db(cfg.DATABASE_PATH)
    log_json("startup", env=cfg.APP_ENV, version=cfg.APP_VERSION, git_sha=cfg.GIT_SHA,
             db=cfg.DATABASE_PATH, fault_mode=cfg.FAULT_MODE)

    # ---------- helper database ----------
    def get_db():
        if "db" not in g:
            g.db = connect(cfg.DATABASE_PATH)
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    # ---------- middleware: request_id, fault, log, metrik ----------
    @app.before_request
    def before():
        g.request_id = request.headers.get("X-Request-ID") or new_request_id()
        g.start = time.perf_counter()
        g.spans = []
        g.current_span = None
        # Fault terkontrol (SIMULASI) hanya untuk rute bisnis dan hanya di staging/dev.
        if (cfg.FAULT_ALLOWED and cfg.FAULT_MODE == "business_503"
                and request.path.startswith(BUSINESS_PREFIXES)):
            log_json("fault_injected", mode=cfg.FAULT_MODE, route=request.path,
                     note="SIMULASI gangguan terkontrol")
            return jsonify(error="SIMULASI: layanan bisnis tidak tersedia (fault injection)",
                           request_id=g.request_id), 503

    @app.after_request
    def after(resp):
        dur_ms = (time.perf_counter() - g.get("start", time.perf_counter())) * 1000
        route = request.url_rule.rule if request.url_rule else request.path
        resp.headers["X-Request-ID"] = g.get("request_id", "")
        resp.headers["X-App-Version"] = cfg.APP_VERSION
        if not any(route.startswith(p) for p in EXCLUDED_ROUTES):
            app.metrics.record(route, resp.status_code, dur_ms)
        log_json("request", method=request.method, route=route, path=request.path,
                 status=resp.status_code, duration_ms=round(dur_ms, 2), spans=len(g.get("spans", [])))
        return resp

    # ---------- logika bisnis ----------
    def list_tickets(status=None):
        # v1.1.0: filter status opsional
        with span("db.list_tickets", status_filter=status or "semua"):
            if status:
                rows = get_db().execute(
                    "SELECT * FROM tickets WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
            else:
                rows = get_db().execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def read_status_filter():
        status = (request.args.get("status") or "").strip().lower()
        if status and status not in STATUSES:
            raise ValidationError(f"Filter status harus salah satu dari: {', '.join(STATUSES)}")
        return status or None

    def create_ticket(data):
        clean = validate_ticket(data)
        ts = now_iso()
        with span("db.insert_ticket"):
            db = get_db()
            cur = db.execute(
                "INSERT INTO tickets (title, location, category, reporter, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 'baru', ?, ?)",
                (clean["title"], clean["location"], clean["category"], clean["reporter"], ts, ts))
            db.commit()
        return get_ticket(cur.lastrowid)

    def get_ticket(ticket_id):
        with span("db.get_ticket", ticket_id=ticket_id):
            row = get_db().execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return dict(row) if row else None

    def change_status(ticket_id, new_status):
        new_status = (new_status or "").strip().lower()
        if new_status not in STATUSES:
            raise ValidationError(f"Status harus salah satu dari: {', '.join(STATUSES)}")
        ticket = get_ticket(ticket_id)
        if ticket is None:
            return None
        if new_status not in ALLOWED_TRANSITIONS[ticket["status"]]:
            raise BusinessRuleError(
                f"Status tidak boleh berubah dari '{ticket['status']}' ke '{new_status}'. "
                "Urutan yang sah: baru -> dikerjakan -> selesai")
        with span("db.update_status", ticket_id=ticket_id):
            db = get_db()
            db.execute("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                       (new_status, now_iso(), ticket_id))
            db.commit()
        return get_ticket(ticket_id)

    def summary():
        # v1.1.0: hitung di database dengan GROUP BY (memakai index status),
        # tidak lagi mengirim semua baris ke Python seperti v1.0.0.
        with span("db.summary_group_by"):
            rows = get_db().execute("SELECT status, COUNT(*) AS n FROM tickets GROUP BY status").fetchall()
        counts = {s: 0 for s in STATUSES}
        for r in rows:
            counts[r["status"]] = r["n"]
        return {"per_status": counts, "total": sum(counts.values())}

    # ---------- halaman HTML (3 layar inti) ----------
    @app.get("/")
    def index():
        return redirect(url_for("tickets_page"))

    @app.get("/tickets")
    def tickets_page():
        try:
            status = read_status_filter()
        except ValidationError as e:
            return render_template("tickets.html", tickets=[], statuses=STATUSES, transitions=ALLOWED_TRANSITIONS,
                                   cfg=cfg, error=str(e), current=None), 400
        return render_template("tickets.html", tickets=list_tickets(status), statuses=STATUSES,
                               transitions=ALLOWED_TRANSITIONS, cfg=cfg, current=status)

    @app.route("/tickets/new", methods=["GET", "POST"])
    def new_ticket_page():
        error, form = None, {}
        if request.method == "POST":
            form = request.form.to_dict()
            try:
                create_ticket(form)
                return redirect(url_for("tickets_page"))
            except ValidationError as e:
                error = str(e)
        status = 400 if error else 200
        return render_template("new_ticket.html", categories=CATEGORIES, error=error,
                               form=form, cfg=cfg), status

    @app.post("/tickets/<int:ticket_id>/status")
    def change_status_page(ticket_id):
        try:
            if change_status(ticket_id, request.form.get("status")) is None:
                return "Tiket tidak ditemukan", 404
        except (ValidationError, BusinessRuleError) as e:
            return render_template("tickets.html", tickets=list_tickets(), statuses=STATUSES,
                                   transitions=ALLOWED_TRANSITIONS, cfg=cfg, error=str(e)), 409
        return redirect(url_for("tickets_page"))

    @app.get("/summary")
    def summary_page():
        return render_template("summary.html", summary=summary(), cfg=cfg)

    # ---------- REST API (dipakai tes, smoke test, dan benchmark) ----------
    @app.get("/api/tickets")
    def api_list():
        try:
            status = read_status_filter()
        except ValidationError as e:
            return jsonify(error=str(e), request_id=g.request_id), 400
        return jsonify(tickets=list_tickets(status), request_id=g.request_id)

    @app.post("/api/tickets")
    def api_create():
        try:
            ticket = create_ticket(request.get_json(silent=True) or {})
        except ValidationError as e:
            return jsonify(error=str(e), request_id=g.request_id), 400
        return jsonify(ticket=ticket, request_id=g.request_id), 201

    @app.get("/api/tickets/<int:ticket_id>")
    def api_get(ticket_id):
        ticket = get_ticket(ticket_id)
        if ticket is None:
            return jsonify(error="Tiket tidak ditemukan", request_id=g.request_id), 404
        return jsonify(ticket=ticket, request_id=g.request_id)

    @app.patch("/api/tickets/<int:ticket_id>/status")
    def api_change_status(ticket_id):
        body = request.get_json(silent=True) or {}
        try:
            ticket = change_status(ticket_id, body.get("status"))
        except ValidationError as e:
            return jsonify(error=str(e), request_id=g.request_id), 400
        except BusinessRuleError as e:
            return jsonify(error=str(e), request_id=g.request_id), 409
        if ticket is None:
            return jsonify(error="Tiket tidak ditemukan", request_id=g.request_id), 404
        return jsonify(ticket=ticket, request_id=g.request_id)

    @app.get("/api/summary")
    def api_summary():
        return jsonify(summary=summary(), request_id=g.request_id)

    # ---------- endpoint operasional ----------
    @app.get("/health")
    def health():
        # Proses hidup dan bisa menjawab. Tidak mengecek database.
        return jsonify(status="ok", service="sdi-helpdesk")

    @app.get("/ready")
    def ready():
        # Siap melayani: database bisa dibaca dan ditulis.
        try:
            with span("db.ready_check"):
                get_db().execute("SELECT 1 FROM tickets LIMIT 1").fetchall()
            return jsonify(status="ready", database="ok")
        except sqlite3.Error as e:
            return jsonify(status="not_ready", database=str(e)), 503

    @app.get("/version")
    def version():
        return jsonify(service="sdi-helpdesk", version=cfg.APP_VERSION, commit=cfg.GIT_SHA,
                       environment=cfg.APP_ENV, fault_mode=cfg.FAULT_MODE if cfg.FAULT_ALLOWED else "off")

    @app.get("/api/metrics")
    def metrics_json():
        snap = app.metrics.snapshot(cfg)
        snap.update(version=cfg.APP_VERSION, commit=cfg.GIT_SHA, environment=cfg.APP_ENV)
        return jsonify(snap)

    @app.get("/metrics")
    def metrics_prometheus():
        s = app.metrics.snapshot(cfg)
        lines = [
            f'helpdesk_requests_window{{class="2xx_3xx"}} {s["success_2xx_3xx"]}',
            f'helpdesk_requests_window{{class="4xx"}} {s["client_errors_4xx"]}',
            f'helpdesk_requests_window{{class="5xx"}} {s["server_errors_5xx"]}',
            f'helpdesk_success_rate {s["success_rate"] if s["success_rate"] is not None else "NaN"}',
            f'helpdesk_p95_ms {s["p95_ms"] if s["p95_ms"] is not None else "NaN"}',
            f'helpdesk_alert_state{{state="{s["alert_state"]}"}} 1',
            f'helpdesk_info{{version="{cfg.APP_VERSION}",commit="{cfg.GIT_SHA}",env="{cfg.APP_ENV}"}} 1',
        ]
        return "\n".join(lines) + "\n", 200, {"Content-Type": "text/plain; version=0.0.4"}

    @app.get("/dashboard")
    def dashboard():
        return render_template("dashboard.html", cfg=cfg)

    return app


app = None  # dibuat oleh wsgi.py
