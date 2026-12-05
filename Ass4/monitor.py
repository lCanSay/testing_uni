"""Sample CPU of the Locust process (and optionally the target) once a second.

Usage: python monitor.py --pid <locust_pid> --out results/u50_cpu.csv [--target-pid <pid>]

Runs until the Locust process exits. cpu_percent is per process and can go
above 100% when the process uses more than one core; Locust's load generation
runs in one gevent loop, so ~100% means the generator is saturated.
"""
import argparse
import csv
import time

import psutil


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-pid", type=int)
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    locust = psutil.Process(args.pid)
    target = psutil.Process(args.target_pid) if args.target_pid else None
    locust.cpu_percent(None)
    if target:
        target.cpu_percent(None)
    psutil.cpu_percent(None)

    start = time.time()
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["elapsed_s", "locust_cpu_percent", "target_cpu_percent", "system_cpu_percent"])
        while True:
            time.sleep(args.interval)
            try:
                lc = locust.cpu_percent(None)
            except psutil.NoSuchProcess:
                break
            try:
                tc = target.cpu_percent(None) if target else ""
            except psutil.NoSuchProcess:
                tc = ""
            sc = psutil.cpu_percent(None)
            w.writerow([round(time.time() - start, 1), lc, tc, sc])
            f.flush()


if __name__ == "__main__":
    main()
