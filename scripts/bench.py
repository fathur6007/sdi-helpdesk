"""Eksperimen kinerja: kirim N request valid dengan concurrency tetap, lalu hitung
throughput, error rate, dan P95 (nearest-rank). Hanya memakai library standar.

Contoh: python scripts/bench.py --url http://localhost:8081 --path /api/summary -n 100 -c 10 --label baseline
"""
import argparse
import json
import math
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def one(url):
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:
        status = 0
    return status, (time.perf_counter() - t0) * 1000


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", required=True)
    p.add_argument("--path", default="/api/summary")
    p.add_argument("-n", type=int, default=100)
    p.add_argument("-c", type=int, default=10)
    p.add_argument("--label", default="run")
    p.add_argument("--out", default="")
    a = p.parse_args()
    base = a.url.rstrip("/")
    version = json.loads(urllib.request.urlopen(base + "/version").read())
    for _ in range(5):  # pemanasan, tidak dihitung
        one(base + a.path)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.c) as ex:
        results = list(ex.map(lambda _: one(base + a.path), range(a.n)))
    elapsed = time.perf_counter() - t0

    lat = sorted(d for _, d in results)
    errors = sum(1 for s, _ in results if s == 0 or s >= 500)
    p95 = lat[math.ceil(0.95 * len(lat)) - 1]
    report = {
        "label": a.label, "version": version.get("version"), "commit": version.get("commit"),
        "path": a.path, "requests": a.n, "concurrency": a.c,
        "duration_sec": round(elapsed, 3), "throughput_rps": round(a.n / elapsed, 1),
        "error_rate": round(errors / a.n, 4), "p50_ms": round(lat[len(lat) // 2], 2),
        "p95_ms": round(p95, 2), "max_ms": round(lat[-1], 2),
    }
    print(json.dumps(report, indent=2))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
