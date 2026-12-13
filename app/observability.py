"""Observability sederhana untuk satu aplikasi:
- log JSON per request (waktu, service, request_id, route, status, durasi)
- span sederhana: waktu tiap tahap request dan operasi database, dengan ID yang saling terkait
  (ini tracing DI DALAM satu aplikasi, bukan tracing terdistribusi antar-layanan)
- metrik dalam memori: jumlah request, error, success rate, P95, status alert
"""
import json
import logging
import math
import sys
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import g, has_request_context

SERVICE_NAME = "sdi-helpdesk"
# Rute yang tidak dihitung sebagai traffic bisnis (agar health check tidak mengaburkan metrik).
EXCLUDED_ROUTES = {"/health", "/ready", "/version", "/metrics", "/api/metrics", "/dashboard", "/static"}

_logger = logging.getLogger(SERVICE_NAME)
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False


def log_json(event, **fields):
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "service": SERVICE_NAME,
        "event": event,
    }
    if has_request_context() and getattr(g, "request_id", None):
        record["request_id"] = g.request_id
    record.update(fields)
    _logger.info(json.dumps(record, ensure_ascii=False))


def new_request_id():
    return uuid.uuid4().hex[:16]


@contextmanager
def span(name, **attrs):
    """Mencatat durasi satu tahap. Contoh: with span("db.insert_ticket"): ..."""
    span_id = uuid.uuid4().hex[:8]
    parent = getattr(g, "current_span", None) if has_request_context() else None
    if has_request_context():
        g.current_span = span_id
    start = time.perf_counter()
    status = "ok"
    try:
        yield span_id
    except Exception:
        status = "error"
        raise
    finally:
        dur_ms = (time.perf_counter() - start) * 1000
        if has_request_context():
            g.current_span = parent
            g.setdefault("spans", []).append(
                {"span_id": span_id, "parent_id": parent, "name": name, "duration_ms": round(dur_ms, 2)})
        log_json("span", span_id=span_id, parent_id=parent, name=name,
                 duration_ms=round(dur_ms, 2), status=status, **attrs)


def percentile_nearest_rank(values, pct):
    """P95 metode nearest-rank: urutkan durasi, ambil elemen ke-ceil(0.95 * n)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(pct / 100 * len(ordered))
    return ordered[max(rank, 1) - 1]


class Metrics:
    """Menyimpan request terakhir dalam memori (sliding window).
    Catatan: metrik hilang saat container di-restart; ini cukup untuk aplikasi kecil."""

    def __init__(self, maxlen=10000):
        self._lock = threading.Lock()
        self._events = deque(maxlen=maxlen)   # (timestamp, route, status, duration_ms)
        self.started_at = time.time()
        self.total_since_start = 0

    def record(self, route, status, duration_ms):
        with self._lock:
            self._events.append((time.time(), route, status, duration_ms))
            self.total_since_start += 1

    def reset(self):
        with self._lock:
            self._events.clear()

    def snapshot(self, cfg):
        now = time.time()
        window = cfg.METRICS_WINDOW_SEC
        with self._lock:
            events = [e for e in self._events if now - e[0] <= window]
        ok_2xx_3xx = [e for e in events if e[2] < 400]
        client_4xx = [e for e in events if 400 <= e[2] < 500]
        server_5xx = [e for e in events if e[2] >= 500]
        # Denominator success rate = request yang valid (2xx/3xx + 5xx).
        # 4xx = input pengguna salah, dipisahkan karena bukan gangguan layanan.
        valid = len(ok_2xx_3xx) + len(server_5xx)
        success_rate = (len(ok_2xx_3xx) / valid) if valid else None
        error_rate = (len(server_5xx) / valid) if valid else None
        p95 = percentile_nearest_rank([e[3] for e in ok_2xx_3xx + server_5xx], 95)
        last_ts = max((e[0] for e in events), default=None)

        alerts = []
        if last_ts is None or now - last_ts > cfg.STALE_AFTER_SEC:
            state = "STALE"
            alerts.append(f"Tidak ada traffic bisnis dalam {cfg.STALE_AFTER_SEC} detik terakhir")
        elif valid < cfg.ALERT_MIN_REQUESTS:
            state = "INSUFFICIENT_DATA"
            alerts.append(f"Data belum cukup: {valid} < {cfg.ALERT_MIN_REQUESTS} request valid")
        else:
            state = "OK"
            if error_rate > cfg.ALERT_ERROR_RATE:
                state = "ALERT"
                alerts.append(f"Error rate {error_rate:.1%} > {cfg.ALERT_ERROR_RATE:.0%}")
            if p95 is not None and p95 > cfg.ALERT_P95_MS:
                state = "ALERT"
                alerts.append(f"P95 {p95:.0f} ms > {cfg.ALERT_P95_MS:.0f} ms")

        return {
            "window_sec": window,
            "requests_in_window": len(events),
            "valid_requests": valid,
            "success_2xx_3xx": len(ok_2xx_3xx),
            "client_errors_4xx": len(client_4xx),
            "server_errors_5xx": len(server_5xx),
            "success_rate": None if success_rate is None else round(success_rate, 4),
            "error_rate": None if error_rate is None else round(error_rate, 4),
            "p95_ms": None if p95 is None else round(p95, 2),
            "p95_method": "nearest-rank atas durasi request valid dalam window",
            "last_request_age_sec": None if last_ts is None else round(now - last_ts, 1),
            "alert_state": state,
            "alerts": alerts,
            "total_requests_since_start": self.total_since_start,
            "uptime_sec": round(now - self.started_at, 1),
        }
