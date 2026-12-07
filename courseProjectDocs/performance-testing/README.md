# Performance Testing

Results are in [report.md](report.md).

## Setup

From the repo root:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -e '.[dev]'
pip install psutil
```

## Load test

`load_test.py` starts a local HTTP server and runs `http GET` with N concurrent users for a set time. It prints throughput, latency, CPU and memory.

```bash
# python courseProjectDocs/performance-testing/load_test.py <users> <seconds>
python courseProjectDocs/performance-testing/load_test.py 1 15    # baseline
python courseProjectDocs/performance-testing/load_test.py 10 60   # load test
```

## Profiling one request

```bash
python -m http.server 8765 --bind 127.0.0.1 &
python -m cProfile -s cumtime -m httpie --ignore-stdin GET 127.0.0.1:8765 | head -40
python -X importtime -m httpie --ignore-stdin GET 127.0.0.1:8765 2>&1 >/dev/null | sort -t'|' -k2 -n | tail -12
kill %1
```

Numbers depend on the machine. Close other programs before a run.

## Spike test (Tenzin)

`spike_test.py` runs the same `http GET` flow in three 20 s phases: 1 user, a sudden jump to 20 users, then 1 user again. It prints a table per phase and the recovery time, and saves `spike_results.csv` and `spike_chart.png` here.

```bash
pip install psutil matplotlib
python courseProjectDocs/performance-testing/spike_test.py 1 20 20
```