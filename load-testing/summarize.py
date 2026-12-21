"""Summarises Locust CSV output for the before/after horizontal-scaling comparison.

Usage: python3 summarize.py <csv-prefix-A> <csv-prefix-B>
Reads <prefix>_stats.csv (whole run) and <prefix>_stats_history.csv (per-second
samples; the last 90 s are used as the "steady state" window).
"""
import csv
import sys


def load_totals(prefix):
    with open(f"{prefix}_stats.csv") as f:
        for row in csv.DictReader(f):
            if row["Name"] == "Aggregated":
                return row
    raise SystemExit(f"no aggregated row in {prefix}_stats.csv")


def steady_state(prefix, window=90):
    with open(f"{prefix}_stats_history.csv") as f:
        rows = [r for r in csv.DictReader(f) if r["Name"] == "Aggregated" and r["50%"] not in ("N/A", "0")]
    rows = rows[-window:]
    avg = lambda key: sum(float(r[key]) for r in rows) / max(len(rows), 1)  # noqa: E731
    return {"rps": avg("Requests/s"), "p50": avg("50%"), "p95": avg("95%")}


def describe(prefix):
    t = load_totals(prefix)
    s = steady_state(prefix)
    req, fail = int(t["Request Count"]), int(t["Failure Count"])
    return {
        "requests": req,
        "failures": fail,
        "error %": 100.0 * fail / max(req, 1),
        "avg ms": float(t["Average Response Time"]),
        "median ms": float(t["Median Response Time"]),
        "p95 ms": float(t["95%"]),
        "throughput req/s": float(t["Requests/s"]),
        "steady p50 ms": s["p50"],
        "steady p95 ms": s["p95"],
        "steady req/s": s["rps"],
    }


def main():
    a, b = describe(sys.argv[1]), describe(sys.argv[2])
    print(f"{'Metric':<22}{'Before scaling':>18}{'After scaling':>18}{'Change':>12}")
    print("-" * 70)
    for key in a:
        va, vb = a[key], b[key]
        change = f"{(vb - va) / va * 100:+.1f}%" if va else "n/a"
        fmt = "{:>18.0f}" if key in ("requests", "failures") else "{:>18.2f}"
        print(f"{key:<22}" + fmt.format(va) + fmt.format(vb) + f"{change:>12}")


if __name__ == "__main__":
    main()
