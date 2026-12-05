# Prediction (written before any load run)

Model: closed system. Each virtual user sends a request, waits for the
response, thinks, and repeats. The server is a queue with `WORKERS = 8`
parallel slots (one shared semaphore) in front of `time.sleep()`.

Little's Law: `L = λ × W`.

## Inputs

| Parameter | Value |
|---|---|
| Workers (semaphore slots) | 8 |
| `GET /items` | 60%, 0.05 s |
| `GET /items/[id]` | 30%, 0.05 s |
| `GET /checkout` | 10%, 0.20 s |
| Think time | `between(0.5, 1.5)`, mean Z = 1.0 s |

## 1. Weighted mean processing time per request

```
S = 0.6 × 0.05 + 0.3 × 0.05 + 0.1 × 0.20
  = 0.030 + 0.015 + 0.020
  = 0.065 s  (65 ms)
```

## 2. Server capacity

Little's Law applied to the 8 slots: at most `L = 8` requests are being
processed, each takes `W = S = 0.065 s`, so

```
X_max = WORKERS / S = 8 / 0.065 ≈ 123 req/s
```

## 3. Throughput of one virtual user at low load

At low load there is no queue, so response time R ≈ S = 0.065 s
(plus a few ms of HTTP overhead, ignored here).

```
x_user = 1 / (Z + R) = 1 / (1.0 + 0.065) = 1 / 1.065 ≈ 0.939 req/s
```

## 4. Number of users at the knee

The knee is where the users' demand equals the capacity:

```
N* = X_max / x_user = 123.08 × 1.065 ≈ 131 users
```

Rounded: **knee ≈ 130 users, ≈ 123 req/s**.

Load levels chosen around it (0.4×, 0.8×, 1.0×, 1.2×, 1.6×):
**50, 105, 130, 155, 210 users**.

## 5. Expected behaviour

Offered load = users × 0.939 req/s.

| Users | Offered req/s | Expected throughput | Expected mean R |
|---:|---:|---:|---:|
| 50 | 47 | ≈ 47 | ≈ 65 ms |
| 105 | 99 | ≈ 95–99 | ≈ 70–100 ms |
| 130 | 122 | ≈ 110–120 | ≈ 100–200 ms |
| 155 | 146 | ≈ 123 (flat) | ≈ 155/123 − 1.0 ≈ 260 ms |
| 210 | 197 | ≈ 123 (flat) | ≈ 210/123 − 1.0 ≈ 700 ms |

Above the knee the throughput can't grow, so Little's Law over the whole
loop (`N = X × (R + Z)`) gives `R = N / X_max − Z`: every extra user adds
about `1 / 123 s ≈ 8 ms` to the mean response time.

**Below the knee (50, 105 users):**
- Throughput follows offered load: ≈ 0.94 req/s per user.
- p50 ≈ 50 ms (90% of requests are 50 ms endpoints).
- p95 ≈ 200 ms: the slowest 10% of requests are `/checkout`, so p95 and
  p99 fall on `/checkout` time, not on queueing.
- p99 ≈ 200–250 ms.
- At 105 users (utilisation ≈ 0.8) short queues start to form; expect p95
  and p99 a few tens of ms above the service time.

**At the knee (≈ 130 users):** utilisation close to 1. The queue in front
of the semaphore starts to grow in bursts (random think time); p95/p99
grow faster than p50.

**Above the knee (155, 210 users):**
- Throughput flat at ≈ 120 req/s, below offered load.
- All percentiles grow, because every request waits in the semaphore
  queue. p50 ≈ mean queue wait + 50 ms, so ≈ 200 ms at 155 and
  ≈ 600 ms at 210 users. p95/p99 another 150 ms+ above that
  (queue + `/checkout`).
- No errors expected: the server queues requests instead of rejecting them.
  Errors would only come from timeouts, which these levels shouldn't reach.

## Expected sources of error

- HTTP parsing and Python thread switching add time to each request on top
  of `sleep()`, so the measured capacity should be a bit **below** 123 req/s.
- Locust and the target run on the same machine and compete for CPU.
- Think time is random, so arrivals come in bursts and queues appear
  slightly before the computed knee.
