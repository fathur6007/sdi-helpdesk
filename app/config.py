"""Konfigurasi aplikasi. Semua nilai dibaca dari environment variable
(bukan ditulis di kode), sehingga staging dan production bisa berbeda
tanpa mengubah image."""
import os


class Config:
    def __init__(self, overrides=None):
        env = dict(os.environ)
        if overrides:
            env.update(overrides)
        self.APP_ENV = env.get("APP_ENV", "dev")            # dev / staging / production
        self.APP_VERSION = env.get("APP_VERSION", "dev")    # diisi saat build image
        self.GIT_SHA = env.get("GIT_SHA", "unknown")        # commit asal image
        self.DATABASE_PATH = env.get("DATABASE_PATH", "data/helpdesk.db")
        self.SECRET_KEY = env.get("SECRET_KEY", "dev-only-not-secret")
        # Fault injection HANYA boleh aktif di staging (simulasi gangguan).
        self.FAULT_ALLOWED = self.APP_ENV in ("staging", "dev", "test")
        self.FAULT_MODE = env.get("FAULT_MODE", "off")      # off / business_503
        # Ambang alert (bisa diubah lewat environment).
        self.METRICS_WINDOW_SEC = int(env.get("METRICS_WINDOW_SEC", "300"))
        self.ALERT_MIN_REQUESTS = int(env.get("ALERT_MIN_REQUESTS", "20"))
        self.ALERT_ERROR_RATE = float(env.get("ALERT_ERROR_RATE", "0.05"))
        self.ALERT_P95_MS = float(env.get("ALERT_P95_MS", "500"))
        self.STALE_AFTER_SEC = int(env.get("STALE_AFTER_SEC", "120"))
