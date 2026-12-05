"""Build result tables and results/knee.png from Locust CSV files.

Every latency, count and throughput number is copied from results/u<N>_stats.csv
as Locust wrote it. Percentiles are never averaged across levels or endpoints.
Derived values (all labelled as such): error rate = Failure Count / Request Count,
offered req/s = users x predicted per-user rate, Locust CPU = mean/max of
results/u<N>_cpu.csv.

Writes results/summary.md and replaces the blocks between
<!-- RESULTS:START --> / <!-- RESULTS:END --> and
<!-- REQUIREMENT:START --> / <!-- REQUIREMENT:END --> in README.md.
"""
import csv
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
RESULTS = HERE / "results"
README = HERE / "README.md"

# From PREDICTION.md (committed before the runs).
PER_USER_RPS = 1 / (1.0 + 0.065)   # 0.939 req/s
PREDICTED_CAPACITY = 8 / 0.065     # 123 req/s
PREDICTED_KNEE = 131

# Performance requirement (README section 5).
REQ_USERS = 105
REQ_P95_MS = 300
REQ_P99_MS = 500
REQ_ERR_PCT = 1.0
REQ_DURATION = "150 s"

ENDPOINT_ORDER = ["GET /items", "GET /items/[id]", "GET /checkout"]


def levels():
    found = []
    for p in RESULTS.glob("u*_stats.csv"):
        m = re.fullmatch(r"u(\d+)_stats\.csv", p.name)
        if m:
            found.append(int(m.group(1)))
    return sorted(found)


def read_stats(n):
    with open(RESULTS / f"u{n}_stats.csv", newline="") as f:
        return {row["Name"]: row for row in csv.DictReader(f)}


def read_cpu(n):
    path = RESULTS / f"u{n}_cpu.csv"
    if not path.exists():
        return None
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    vals = [float(r["locust_cpu_percent"]) for r in rows[1:]]  # skip startup sample
    tvals = [float(r["target_cpu_percent"]) for r in rows[1:] if r["target_cpu_percent"]]
    if not vals:
        return None
    out = {"mean": sum(vals) / len(vals), "max": max(vals)}
    if tvals:
        out["target_mean"] = sum(tvals) / len(tvals)
    return out


def ms(row, col):
    """Percentile / response time cell exactly as in the CSV, in ms."""
    v = float(row[col])
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}"


def pct(row, col):
    return f"{ms(row, col)} (n={row['Request Count']})"


def err_rate(row):
    req = int(row["Request Count"])
    fail = int(row["Failure Count"])
    return 100.0 * fail / req if req else 0.0


def main_table(data, cpu):
    lines = [
        "| Users (offered) | Offered req/s (users × 0.939) | Throughput (req/s) | Mean (ms) "
        "| p50 (ms) | p95 (ms) | p99 (ms) | Error rate | Requests (n) | Locust CPU mean / max |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for n, rows in data.items():
        a = rows["Aggregated"]
        c = cpu.get(n)
        cpu_cell = f"{c['mean']:.0f}% / {c['max']:.0f}%" if c else "n/a"
        lines.append(
            f"| {n} | {n * PER_USER_RPS:.1f} | {float(a['Requests/s']):.1f} | {float(a['Average Response Time']):.0f} "
            f"| {pct(a, '50%')} | {pct(a, '95%')} | {pct(a, '99%')} "
            f"| {err_rate(a):.2f}% ({a['Failure Count']}/{a['Request Count']}) | {a['Request Count']} | {cpu_cell} |"
        )
    return "\n".join(lines)


def endpoint_table(rows):
    lines = [
        "| Endpoint | Throughput (req/s) | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Error rate | Requests (n) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ENDPOINT_ORDER + ["Aggregated"]:
        r = rows.get(name)
        if r is None:
            continue
        label = f"**{name}**" if name == "Aggregated" else f"`{name}`"
        lines.append(
            f"| {label} | {float(r['Requests/s']):.1f} | {float(r['Average Response Time']):.0f} "
            f"| {pct(r, '50%')} | {pct(r, '95%')} | {pct(r, '99%')} | {float(r['Max Response Time']):.0f} "
            f"| {err_rate(r):.2f}% | {r['Request Count']} |"
        )
    return "\n".join(lines)


def requirement_block(data):
    rows = data.get(REQ_USERS)
    if rows is None:
        return f"_No run at {REQ_USERS} users yet._"
    a = rows["Aggregated"]
    p95, p99, err = float(a["95%"]), float(a["99%"]), err_rate(a)
    checks = [
        ("p95", f"{ms(a, '95%')} ms", f"< {REQ_P95_MS} ms", p95 < REQ_P95_MS),
        ("p99", f"{ms(a, '99%')} ms", f"< {REQ_P99_MS} ms", p99 < REQ_P99_MS),
        ("Error rate", f"{err:.2f}% ({a['Failure Count']}/{a['Request Count']})", f"< {REQ_ERR_PCT:g}%", err < REQ_ERR_PCT),
    ]
    lines = [
        f"Measured at {REQ_USERS} users (`results/u{REQ_USERS}_stats.csv`, row `Aggregated`, "
        f"n = {a['Request Count']}, {REQ_DURATION} after ramp-up):",
        "",
        "| Metric | Measured | Required | Result |",
        "|---|---:|---:|---|",
    ]
    for name, got, need, ok in checks:
        lines.append(f"| {name} | {got} | {need} | {'PASS' if ok else 'FAIL'} |")
    overall = all(c[3] for c in checks)
    lines += ["", f"**Overall: {'PASS' if overall else 'FAIL'}.**"]
    return "\n".join(lines)


def plot(data):
    users = list(data)
    thr = [float(data[n]["Aggregated"]["Requests/s"]) for n in users]
    p95 = [float(data[n]["Aggregated"]["95%"]) for n in users]
    offered = [n * PER_USER_RPS for n in users]

    blue, orange, ink, ink2, grid = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": ink2, "axes.labelcolor": ink,
                         "xtick.color": ink2, "ytick.color": ink2})
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(8, 6.5),
                                   gridspec_kw={"height_ratios": [1, 1], "hspace": 0.12})

    for ax in (ax1, ax2):
        ax.grid(axis="y", color=grid, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.axvline(PREDICTED_KNEE, color=ink2, linestyle=":", linewidth=1)

    ax1.plot(users, offered, color=orange, linewidth=2, marker="o", markersize=6, label="Offered (users × 0.939)")
    ax1.plot(users, thr, color=blue, linewidth=2, marker="o", markersize=7, label="Measured throughput")
    ax1.axhline(PREDICTED_CAPACITY, color=ink2, linestyle="--", linewidth=1)
    ax1.text(users[0], PREDICTED_CAPACITY + 3, f"predicted capacity {PREDICTED_CAPACITY:.0f} req/s",
             color=ink2, fontsize=9, va="bottom")
    for x, y in zip(users, thr):
        ax1.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(0, -15),
                     ha="center", color=ink, fontsize=9)
    ax1.set_ylabel("Throughput (req/s)")
    ax1.set_ylim(0, max(max(offered), PREDICTED_CAPACITY) * 1.15)
    ax1.legend(frameon=False, loc="upper left")
    ax1.set_title("Throughput and p95 vs users (shared X axis, separate Y axes)", color=ink, loc="left")

    ax2.plot(users, p95, color=blue, linewidth=2, marker="o", markersize=7, label="p95 (Aggregated)")
    ax2.axhline(REQ_P95_MS, color=ink2, linestyle="--", linewidth=1)
    ax2.text(users[0], REQ_P95_MS + 10, f"requirement p95 < {REQ_P95_MS} ms", color=ink2, fontsize=9, va="bottom")
    for x, y in zip(users, p95):
        ax2.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(0, 8),
                     ha="center", color=ink, fontsize=9)
    ax2.set_ylabel("p95 response time (ms)")
    ax2.set_xlabel("Concurrent users")
    ax2.set_ylim(0, max(max(p95), REQ_P95_MS) * 1.2)
    ax2.text(PREDICTED_KNEE, ax2.get_ylim()[1], f" predicted knee ≈ {PREDICTED_KNEE}",
             color=ink2, fontsize=9, va="top")
    ax2.set_xticks(users)

    fig.savefig(RESULTS / "knee.png", dpi=150, bbox_inches="tight")


def replace_block(text, tag, content):
    pattern = re.compile(rf"(<!-- {tag}:START -->\n).*?(<!-- {tag}:END -->)", re.S)
    if not pattern.search(text):
        return text
    return pattern.sub(lambda m: m.group(1) + content + "\n" + m.group(2), text)


def main():
    ns = levels()
    if not ns:
        raise SystemExit("no results/u<N>_stats.csv found, run run_load.sh first")
    data = {n: read_stats(n) for n in ns}
    cpu = {n: c for n in ns if (c := read_cpu(n))}
    top = ns[-1]

    results_md = "\n".join([
        "### All levels (row `Aggregated`)",
        "",
        main_table(data, cpu),
        "",
        "Percentiles and mean are copied from the CSV; `n` is the `Request Count` of the same row. "
        "Error rate = `Failure Count / Request Count`. Offered req/s is the prediction "
        "(users × 0.939 req/s), not a measurement. Locust CPU is from `results/u<N>_cpu.csv` "
        "(100% = one core).",
        "",
        f"### Per endpoint at the highest level ({top} users)",
        "",
        endpoint_table(data[top]),
        "",
        "![Throughput and p95 vs users](results/knee.png)",
    ])

    all_endpoints = "\n\n".join(f"### {n} users\n\n{endpoint_table(data[n])}" for n in ns)
    (RESULTS / "summary.md").write_text(
        "# Load test summary (generated by summarize.py)\n\n" + results_md.replace("results/knee.png", "knee.png")
        + "\n\n## Per endpoint, every level\n\n" + all_endpoints + "\n\n## Requirement\n\n"
        + requirement_block(data) + "\n"
    )
    plot(data)

    if README.exists():
        text = README.read_text()
        text = replace_block(text, "RESULTS", results_md)
        text = replace_block(text, "REQUIREMENT", requirement_block(data))
        README.write_text(text)

    print(results_md)
    print()
    print(requirement_block(data))


if __name__ == "__main__":
    main()
