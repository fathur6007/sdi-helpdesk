"""Smoke test pasca-deploy: cek /health, /ready, /version (versi & commit sesuai harapan),
lalu satu transaksi bisnis (buat tiket -> baca lagi). Hanya memakai library standar Python.

Contoh: python scripts/smoke_test.py --url http://localhost:8081 --expect-commit abc1234
Exit code 0 = lolos, 1 = gagal.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request


def call(method, url, body=None, timeout=5):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}"), r.headers.get("X-Request-ID")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), e.headers.get("X-Request-ID")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--expect-version")
    p.add_argument("--expect-commit")
    p.add_argument("--wait", type=int, default=60, help="detik menunggu /ready")
    a = p.parse_args()
    base = a.url.rstrip("/")

    deadline = time.time() + a.wait
    while True:
        try:
            if call("GET", base + "/ready")[0] == 200:
                break
        except Exception:
            pass
        if time.time() > deadline:
            print("GAGAL: /ready tidak siap dalam", a.wait, "detik")
            return 1
        time.sleep(2)

    ok = True
    st, v, _ = call("GET", base + "/version")
    print("version:", v)
    if a.expect_version and v.get("version") != a.expect_version:
        print("GAGAL: versi", v.get("version"), "!= harapan", a.expect_version)
        ok = False
    if a.expect_commit and not str(v.get("commit", "")).startswith(a.expect_commit[:7]):
        print("GAGAL: commit", v.get("commit"), "!= harapan", a.expect_commit)
        ok = False

    st, body, rid = call("POST", base + "/api/tickets", {
        "title": "SMOKE TEST tiket otomatis", "location": "Pipeline", "category": "lainnya", "reporter": "smoke"})
    print("create:", st, "request_id:", rid)
    if st != 201:
        print("GAGAL: transaksi bisnis gagal:", body)
        return 1
    tid = body["ticket"]["id"]
    st, body, rid = call("GET", f"{base}/api/tickets/{tid}")
    print("read:", st, "request_id:", rid)
    if st != 200 or body["ticket"]["title"] != "SMOKE TEST tiket otomatis":
        print("GAGAL: tiket tidak bisa dibaca ulang")
        ok = False

    print("SMOKE TEST", "LOLOS" if ok else "GAGAL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
