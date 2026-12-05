Сделай в текущей папке небольшой проект нагрузочного тестирования на Locust с отчётом в README. Всё запускается только локально на `127.0.0.1`. Никаких внешних адресов.

## 1. Target: `target.py`

Возьми за основу этот сервер и внеси изменения, перечисленные ниже:

```python
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORKERS = 5
WORK_SECONDS = 0.05

gate = threading.Semaphore(WORKERS)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        with gate:
            time.sleep(WORK_SECONDS)
            body = json.dumps({"ok": True, "path": self.path}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("listening on http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
```

Изменения:
- `WORKERS = 8`.
- Время обработки зависит от endpoint: `/items` 0.05 s, `/items/<id>` 0.05 s, новый `/checkout` 0.20 s (намеренно медленный). Остальные пути возвращают 404 без захода в semaphore.
- Все endpoints делят один semaphore.
- Параметры задаются через env (`WORKERS`, время каждого endpoint) с этими значениями по умолчанию.
- При старте печатается конфигурация.

## 2. Workload model: `locustfile.py`

- `wait_time = between(0.5, 1.5)` (think time, в среднем 1.0 s).
- Mix: `GET /items` 60%, `GET /items/[id]` 30% (случайный id 1–1000, `name="GET /items/[id]"`), `GET /checkout` 10%. Задай через `@task` weights 6/3/1.
- Проверка ответа через `catch_response`: статус 200 и `"ok": true` в JSON, иначе failure.
- В README укажи, откуда взят mix: аналитики нет, пропорции приняты как допущение (просмотр списка чаще всего, оформление заказа реже всего).

## 3. Prediction (до любого запуска)

Посчитай по Little's Law (`L = λ × W`) и запиши в `PREDICTION.md`:
- взвешенное среднее время обработки одного запроса для этого mix;
- capacity сервера в req/s (`WORKERS / среднее время`);
- req/s от одного virtual user (`1 / (think time + response time при низкой нагрузке)`);
- число users на knee;
- ожидаемое поведение p50/p95/p99 и throughput ниже и выше knee.

Закоммить `PREDICTION.md` **отдельным коммитом до первого прогона**. По истории git должно быть видно, что prediction сделан раньше измерений.

## 4. Performance requirement

В README, в шестичастной форме:
> With **[N] concurrent users** on **[mix из п.2]**: p95 under **[X] ms**, p99 under **[Y] ms**, error rate under **[Z]%**, sustained for **[duration]**, on **[environment]** with **[data volume]**.

Выбери N ниже предсказанного knee, а X/Y/Z реалистичные для этого сервера. Data volume: данных нет, ответы статичные; укажи это прямо.

## 5. Load test

Скрипт `run_load.sh` (и `run_load.ps1` для Windows) прогоняет уровни по очереди в headless-режиме, каждый отдельным процессом:

```bash
locust -f locustfile.py --host http://127.0.0.1:8000 --headless \
  --users <N> --spawn-rate <N> --run-time 150s --reset-stats \
  --csv results/u<N> --only-summary
```

- Уровни: 5–6 штук вокруг предсказанного knee, примерно 0.4×, 0.8×, 1.0×, 1.2×, 1.6× от него (округли). Каждый уровень длится 150 s; `--reset-stats` отбрасывает ramp-up.
- Перед каждым уровнем 10 s паузы.
- Target запускается отдельно, в другом терминале.
- Во время каждого уровня записывай CPU процесса Locust (например, `psutil` в `monitor.py`, в `results/u<N>_cpu.csv`). Если CPU генератора близок к 100%, отметь в отчёте, что результат упёрся в генератор нагрузки.
- `requirements.txt`: `locust`, `psutil` с зафиксированными версиями.

Запусти все уровни сам.

## 6. Results

Скрипт `summarize.py` читает `results/u<N>_stats.csv` (строку `Aggregated` и строки по endpoint) и строит таблицу:

| Users (offered) | Throughput (req/s) | p50 | p95 | p99 | Error rate | Requests (n) |

- Все числа берутся **только из CSV**, без пересчёта. Percentiles не усредняй ни между уровнями, ни между endpoints. Mean можно дать отдельной колонкой рядом с percentiles, но не вместо них.
- Рядом с каждым percentile укажи sample size.
- Отдельная таблица по endpoints для самого высокого уровня (чтобы был виден вклад `/checkout`).
- Offered load (users и ожидаемые от них req/s = users × per-user rate) и фактический throughput — разные колонки.
- График `results/knee.png` (matplotlib): по оси X users, throughput и p95 на двух осях Y.

Проверь, что каждое число в README совпадает с CSV.

## 7. README

Разделы:
1. **How to run:** версии Python и Locust, `pip install -r requirements.txt`, запуск target, запуск `run_load.sh`, `summarize.py`.
2. **Conditions:** машина (OS, CPU модель и число ядер, RAM; собери командами, не придумывай), версии Python и Locust, target и генератор на одной машине, конфигурация target, load profile (уровни, spawn rate, длительность, reset-stats), mix и think time, data volume.
3. **Target:** что изменено относительно исходного `target.py` и зачем.
4. **Workload model:** mix и его источник (допущение).
5. **Performance requirement:** из п.4, и выполнено ли оно на уровне N (pass/fail по числам).
6. **Prediction:** ссылка на `PREDICTION.md` и коммит.
7. **Results:** таблицы и график.
8. **Prediction vs measured:** насколько близко capacity и knee. Объясни расхождение: HTTP overhead, scheduling потоков и GIL в Python-сервере, генератор и target на одной машине, разброс think time, вклад медленного `/checkout` в очередь к общему semaphore.


В конце выведи предсказанные и измеренные capacity и knee и список файлов.