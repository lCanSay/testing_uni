# Ass4: Load testing a local server with Locust

A small HTTP server (`target.py`) with 8 worker slots, tested with Locust at
five load levels around the knee predicted by Little's Law. Everything runs
on `127.0.0.1`, with no external addresses.

| File | What it is |
|---|---|
| `target.py` | Server under test |
| `locustfile.py` | Workload model (mix, think time, response checks) |
| `PREDICTION.md` | Little's Law prediction, committed before the first run |
| `run_load.sh` / `run_load.ps1` | Runs all load levels, one Locust process per level |
| `monitor.py` | Samples Locust CPU (and target CPU) once a second |
| `summarize.py` | Builds the tables, `results/summary.md`, `results/knee.png` and the result blocks in this README |
| `results/` | Raw Locust CSVs, CPU samples, chart |
| `prompt.md` | The task prompt |

## 1. How to run

Python 3.13.7, Locust 2.48.0 (versions pinned in `requirements.txt`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# terminal 1: the target
python target.py

# terminal 2: all load levels (≈ 14 min), then the report
./run_load.sh          # Windows: .\run_load.ps1
python summarize.py
```

Target settings come from env variables: `WORKERS`, `ITEMS_SECONDS`,
`ITEM_SECONDS`, `CHECKOUT_SECONDS`, `PORT`. `run_load.sh` accepts
`LEVELS="50 105"`, `RUN_TIME=150s` and `PAUSE=10` for shorter trial runs.

## 2. Conditions

Collected with `lscpu`, `/proc/meminfo`, `/etc/os-release`, `uname -r`:

| | |
|---|---|
| OS | Ubuntu 25.10, kernel 6.17.0-41-generic |
| CPU | AMD Ryzen 5 5625U, 6 cores / 12 threads, max 4.39 GHz |
| RAM | 15 GiB (`MemTotal` 15 755 412 kB); about 1.7 GiB was free during the runs |
| Power | laptop on battery, governor `powersave`, platform profile `balanced` |
| Python / Locust | 3.13.7 / 2.48.0 (`psutil` 7.2.2, `matplotlib` 3.11.2) |
| Placement | target and Locust on the same machine, over loopback `127.0.0.1:8000` |
| Target config | `WORKERS=8`, `/items` 0.05 s, `/items/<id>` 0.05 s, `/checkout` 0.20 s, one shared semaphore |
| Load profile | 50, 105, 130, 155, 210 users, run one after another; spawn rate = users (everyone starts within 1 s); 150 s per level; `--reset-stats` drops the ramp-up; 10 s pause before each level |
| Mix / think time | `/items` 60%, `/items/[id]` 30%, `/checkout` 10%; `between(0.5, 1.5)` s, mean 1.0 s |
| Data volume | none: no database, every response is a static ~30-byte JSON body |

Runs were made on 2026-12-05 between 23:35 and 23:49 (+05:00); a 10 s smoke test at 20 users ran at 23:34:53, after the prediction commit.

## 3. Target

Changes against the original `target.py`:

| Change | Why |
|---|---|
| `WORKERS = 8` | Task requirement; sets capacity at 8 / 0.065 s ≈ 123 req/s |
| Per-endpoint time: `/items` 0.05 s, `/items/<id>` 0.05 s, `/checkout` 0.20 s | Gives a mix with one slow endpoint, so its effect on the shared queue can be measured |
| Unknown paths return 404 without taking a semaphore slot | Wrong URLs can't use up the capacity being measured |
| All endpoints share one semaphore | A slow `/checkout` holds a slot that fast requests also wait for |
| All parameters from env (`WORKERS`, `ITEMS_SECONDS`, `ITEM_SECONDS`, `CHECKOUT_SECONDS`, `PORT`) | Change the config without editing code |
| Config printed at start | The run log shows which config was tested |
| `request_queue_size = 256` (default 5), `daemon_threads = True` | With a listen backlog of 5, a few hundred users connecting in the same second could get connection errors unrelated to the semaphore; daemon threads let Ctrl+C stop the server |
| Query string is ignored when routing | `/items?x=1` still counts as `/items` |

## 4. Workload model

| Request | Share | `@task` weight | Processing time |
|---|---:|---:|---:|
| `GET /items` | 60% | 6 | 0.05 s |
| `GET /items/[id]` (id random 1–1000, one stats name) | 30% | 3 | 0.05 s |
| `GET /checkout` | 10% | 1 | 0.20 s |

Think time `between(0.5, 1.5)`, mean 1.0 s. Every response is checked with
`catch_response`: status 200 and `"ok": true` in the JSON, otherwise it is a
failure.

**Where the mix comes from:** there is no analytics for this service. The
proportions are an assumption: browsing the list is the most frequent
action, opening one item is less frequent, and checkout is the rarest.

## 5. Performance requirement

> With **105 concurrent users** on **the mix `GET /items` 60% / `GET /items/[id]` 30% / `GET /checkout` 10% with 0.5–1.5 s think time**:
> p95 under **300 ms**, p99 under **500 ms**, error rate under **1%**,
> sustained for **150 s (after ramp-up)**, on **one laptop (Ryzen 5 5625U, Ubuntu 25.10, target and Locust on the same machine, loopback)**
> with **no data: no database, static responses**.

105 users is 0.8× the predicted knee (131). The thresholds come from the
service times: below the knee p95 and p99 fall on `/checkout` (200 ms), so
300 / 500 ms leave room for short queues without hiding a saturated server.

<!-- REQUIREMENT:START -->
Measured at 105 users (`results/u105_stats.csv`, row `Aggregated`, n = 14529, 150 s after ramp-up):

| Metric | Measured | Required | Result |
|---|---:|---:|---|
| p95 | 200 ms | < 300 ms | PASS |
| p99 | 260 ms | < 500 ms | PASS |
| Error rate | 0.00% (0/14529) | < 1% | PASS |

**Overall: PASS.**
<!-- REQUIREMENT:END -->

## 6. Prediction

[`PREDICTION.md`](PREDICTION.md), committed in `4161754` ("Ass4: Little's
Law prediction before load runs", 2026-12-05 23:34) before the first load
run (23:35). Check with `git log --format='%h %ad %s' --date=iso -- Ass4`.

Short version: mean processing time 65 ms, capacity 8 / 0.065 ≈ **123 req/s**,
one user ≈ 0.939 req/s, knee ≈ **131 users**.

## 7. Results

Generated by `python summarize.py` from `results/u<N>_stats.csv`. Every
level also has a per-endpoint table in [`results/summary.md`](results/summary.md).

<!-- RESULTS:START -->
### All levels (row `Aggregated`)

| Users (offered) | Offered req/s (users × 0.939) | Throughput (req/s) | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | Requests (n) | Locust CPU mean / max |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 50 | 46.9 | 47.0 | 69 | 53 (n=7046) | 200 (n=7046) | 200 (n=7046) | 0.00% (0/7046) | 7046 | 10% / 13% |
| 105 | 98.6 | 97.0 | 83 | 54 (n=14529) | 200 (n=14529) | 260 (n=14529) | 0.00% (0/14529) | 14529 | 18% / 21% |
| 130 | 122.1 | 116.5 | 121 | 98 (n=17445) | 260 (n=17445) | 360 (n=17445) | 0.00% (0/17445) | 17445 | 21% / 25% |
| 155 | 145.5 | 120.8 | 286 | 280 (n=18096) | 450 (n=18096) | 580 (n=18096) | 0.00% (0/18096) | 18096 | 23% / 29% |
| 210 | 197.2 | 122.6 | 717 | 710 (n=18360) | 900 (n=18360) | 1200 (n=18360) | 0.00% (0/18360) | 18360 | 25% / 28% |

Percentiles and mean are copied from the CSV; `n` is the `Request Count` of the same row. Error rate = `Failure Count / Request Count`. Offered req/s is the prediction (users × 0.939 req/s), not a measurement. Locust CPU is from `results/u<N>_cpu.csv` (100% = one core).

### Per endpoint at the highest level (210 users)

| Endpoint | Throughput (req/s) | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Error rate | Requests (n) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /items` | 73.8 | 701 | 700 (n=11052) | 860 (n=11052) | 1200 (n=11052) | 1746 | 0.00% | 11052 |
| `GET /items/[id]` | 36.9 | 706 | 700 (n=5531) | 860 (n=5531) | 1200 (n=5531) | 1677 | 0.00% | 5531 |
| `GET /checkout` | 11.9 | 855 | 850 (n=1777) | 1000 (n=1777) | 1400 (n=1777) | 1829 | 0.00% | 1777 |
| **Aggregated** | 122.6 | 717 | 710 (n=18360) | 900 (n=18360) | 1200 (n=18360) | 1829 | 0.00% | 18360 |

![Throughput and p95 vs users](results/knee.png)
<!-- RESULTS:END -->

Notes on the numbers:

- Locust stores response times above 100 ms rounded to 2 significant
  digits, so percentiles come out as 200, 260, 1200. The tables show them
  as Locust wrote them.
- The chart has two panels with a shared X axis (users), with throughput
  and p95 on separate Y axes. Two lines with different units on one plot
  are easy to misread, so they are split.
- The Max values at low load (464–520 ms at 50 users) are single outliers.
  They are probably caused by all users starting in the same second and
  their first requests arriving together. They don't affect p99.

### Supplementary check: target CPU

The CPU monitor in the main run recorded the wrong process for the target
(`pgrep` matched the wrapper shell, so the column is 0.0 everywhere). The
Locust CPU column is correct. The lookup in `run_load.sh` is fixed. After
the main run I made one extra 60 s run at 210 users with the fixed lookup,
only to get CPU numbers: `results/check_u210_cpu.csv` (59 samples):

| Process | CPU mean | CPU max |
|---|---:|---:|
| Locust | 21.3% | 26.0% |
| target | 7.0% | 9.0% |
| whole system (12 threads) | 8.0% | 33.7% |

The latency stats of that check run are not used in the report: its
`Requests/s` field (16.3) did not match its own request count over 60 s,
so I dropped the file and kept only the CPU samples.

## 8. Prediction vs measured

| | Predicted (`PREDICTION.md`) | Measured | Difference |
|---|---:|---:|---:|
| Capacity | 8 / 0.065 = 123.1 req/s | 122.6 req/s (210 users), 120.8 (155 users) | −0.4% |
| Per-user rate at low load | 0.939 req/s | 47.0 / 50 = 0.940 req/s | +0.1% |
| Knee | ≈ 131 users | ≈ 130 users (122.6 / 0.940) | −1 user |
| Mean R at 155 users | 155 / 123.1 − 1.0 ≈ 260 ms | 286 ms | +26 ms |
| Mean R at 210 users | 210 / 123.1 − 1.0 ≈ 706 ms | 717 ms | +11 ms |

Little's Law over the whole loop also holds on the measured numbers:
at 210 users `N / X − Z = 210 / 122.6 − 1.0 = 0.713 s` against a measured
mean of 717 ms. At 155 users: `155 / 120.8 − 1.0 = 0.283 s` against 286 ms.

The prediction is close because this server is almost an ideal queue: work
is `time.sleep()`, not CPU. Where the differences come from:

- **HTTP overhead.** Minimum response time is 51 ms for a 50 ms endpoint;
  p50 at 50 users is 53 ms. Part of this time (writing the response) is
  spent inside the semaphore, so each request holds its slot slightly
  longer than the nominal service time. 8 / 122.6 = 65.25 ms per request
  against 65.0 ms nominal, so the capacity drops by about 0.4%.
- **Thread scheduling and the GIL.** The server starts one thread per
  connection (up to 210 threads). Waking a thread after `sleep()` and
  handing over the semaphore takes scheduler time. The GIL doesn't limit
  this test: the target used 7% of one core at 210 users, because threads
  spend their time in `sleep()`, which releases the GIL. With CPU-bound
  work in the handler the GIL would cut capacity well below 8 / S.
- **Generator and target on one machine.** They compete for CPU, but at
  these rates Locust stayed at 7–29% of one core and the whole system averaged 4–7% per level.
  The result is **not** limited by the load generator. The laptop ran on
  battery with the `powersave` governor, which adds wake-up latency, not
  a throughput limit.
- **Random think time.** `between(0.5, 1.5)` makes arrivals bursty. Queues
  appear before the computed knee: at 105 users (utilisation
  97.0 × 0.065 / 8 ≈ 0.79) `/items` p95 is already 120 ms against 54 ms at
  50 users. At 130 users throughput is 116.5, below the offered 122.1: the
  curve bends gradually, with no sharp corner at 131.
- **Slow `/checkout` in the shared semaphore.** `/checkout` is 10% of
  requests but holds 31% of slot time (0.1 × 0.2 / 0.065). At 210 users it
  uses 11.9 × 0.20 = 2.4 of the 8 slots, while `/items` + `/items/[id]` use
  (73.8 + 36.9) × 0.05 = 5.5. Together that is 7.9 of 8 slots (≈ 99%
  busy). Everyone waits in the same queue: at 210 users p50 is 700 ms for
  `/items` and 850 ms for `/checkout`. The difference is exactly the extra
  150 ms of `/checkout` processing; the ~650 ms of queue wait is the same
  for both. A slow endpoint makes the fast ones slow too.

## 9. Conclusion

The knee is at **≈ 130 users, ≈ 120 req/s**, as predicted (131 users,
123 req/s). The rows of the main table show it:

- **50 → 105 users:** throughput follows offered load (47.0 of 46.9,
  97.0 of 98.6); p50 stays at 53–54 ms; p95 stays at 200 ms (the
  `/checkout` time, not queueing).
- **130 users:** throughput 116.5 against 122.1 offered; p50 nearly doubles
  (54 → 98 ms), p95 260 ms, p99 360 ms. This is the start of the knee.
- **155 and 210 users:** throughput is flat (120.8 → 122.6 req/s) while
  offered load grows from 145.5 to 197.2. All percentiles grow by about
  8 ms per extra user (p50 280 → 710 ms, p95 450 → 900 ms). No errors at
  any level: the server queues requests and never rejects them, so
  overload shows up only as latency.

The requirement (105 users, p95 < 300 ms, p99 < 500 ms, errors < 1%)
passes with margin: 200 / 260 ms / 0%. At 155 users it would fail
(p95 450 ms).

What to measure next in a real system, because client-side latency alone
can't separate these:

- **Pool/semaphore occupancy** over time: how many of the 8 slots are busy,
  and the queue length in front of them.
- **Queue wait vs processing time**, recorded separately on the server.
  Here the split is only inferred (p50 700 vs 850 ms); in a real system
  it has to be measured.
- **Server CPU, memory and thread count**, to tell sleep/I-O-bound saturation
  (as here) from CPU or GIL limits.
- **A separate pool for the slow endpoint.** Giving `/checkout` its own
  slots would keep it from pushing up the latency of `/items`. The test is
  worth repeating with this setup and with a larger `/checkout` share.
- **Generator on a separate machine** and a longer soak run to check that
  the plateau stays stable.

## 10. AI usage (Level 1)

**Tool:** Claude Code (model Claude Opus 5.5), in VS Code.

**Prompt:** [`prompt.md`](prompt.md) (the full task text, given unchanged).

**Generated by the AI:** `target.py` (changes to the given server),
`locustfile.py`, `PREDICTION.md`, `monitor.py`, `run_load.sh`
