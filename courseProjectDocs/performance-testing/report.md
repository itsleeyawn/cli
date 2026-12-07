# Performance Testing: HTTPie CLI

## Leon: Load Test

### 1. Test scope and design

HTTPie is a command-line HTTP client, so the "user flow" is one `http GET <url>` command. Each simulated user runs that command in a loop, one after another, as a script or CI job would.

- **Component tested:** the full `http` command (Python startup, imports, argument parsing, request, response formatting).
- **Server:** a local Python `ThreadingHTTPServer` that returns a small JSON body. A local server keeps network time out of the results.
- **Load generator:** [load_test.py](load_test.py) (our script: a thread pool that runs `http` as subprocesses).
- **Resource monitor:** `psutil` (system CPU %, total memory of all running `httpie` processes, sampled every 1 s).
- **Profiler:** `cProfile` and `python -X importtime` on one request.

### 2. Configuration

| | Baseline | Load test |
|---|---|---|
| Concurrent users | 1 | 10 |
| Duration | 15 s | 60 s |
| Ramp-up | none (all users start at once) | none (all users start at once) |
| Think time between requests | 0 | 0 |

Machine: macOS, 10 CPU cores, Python 3.13.

### 3. Results

| Metric | Baseline (1 user) | Load (10 users) |
|---|---|---|
| Requests | 117 | 1196 |
| Errors | 0 | 0 |
| Throughput | 7.8 req/s | 19.9 req/s |
| Latency avg | 129 ms | 502 ms |
| Latency p50 | 127 ms | 485 ms |
| Latency p95 | 139 ms | 665 ms |
| Latency p99 | 237 ms | 860 ms |
| Latency max | 258 ms | 1070 ms |
| CPU (system) avg / max | 31% / 39% | 100% / 100% |
| Memory (httpie processes) avg / max | 47 MB / 59 MB | 446 MB / 524 MB |

Load test over time (10 users):

| Window | Requests | req/s | Avg latency ms | CPU % | Memory MB |
|---|---|---|---|---|---|
| 0-10 s | 212 | 21.2 | 462 | 100 | 457 |
| 10-20 s | 220 | 22.0 | 455 | 100 | 450 |
| 20-30 s | 169 | 16.9 | 575 | 100 | 446 |
| 30-40 s | 191 | 19.1 | 533 | 100 | 458 |
| 40-50 s | 189 | 18.9 | 531 | 100 | 450 |
| 50-60 s | 205 | 20.5 | 487 | 100 | 441 |

Memory stayed flat at about 45 MB for each process. No leak showed up over the 60 s run.

### 4. Performance finding

**HTTPie startup (imports) is the bottleneck. It uses about 70% of each request's time and saturates the CPU under load.**

With 10 users, the CPU stayed at 100% for the full test. Throughput rose only 2.5x (7.8 to 19.9 req/s) for 10x the users, and average latency went up about 4x (129 to 502 ms). The local server does almost no work, so the CPU time goes to the `http` processes.

Profiling one request (`python -m cProfile -s cumtime -m httpie GET 127.0.0.1:8765`):

| Part | Time |
|---|---|
| Total run | 177 ms |
| Module imports | 122 ms (~70%) |
| `httpie.core` import tree (`-X importtime`) | 80 ms |
| of which `requests` (and `urllib3`) | 44 ms |
| of which `httpie.output.formatters.colors` (Pygments) | 11 ms |
| `core.main()` (parse args, send request, print) | 61 ms |
| Bare `python -c pass` for comparison | 18 ms |

The HTTP request itself is a small part of the time. Every invocation pays the same import cost again, so many short `http` calls in parallel are limited by CPU, not by the network or the server.

Recommended improvement: import heavy modules (Pygments formatters, `requests` extras) lazily, only when the command needs them.

## Tenzin: Spike Test

### 1. Test scope and design

A spike test checks what happens when traffic jumps suddenly (for example a CI job or script that starts many `http` calls at once) and whether things go back to normal afterwards.

- **Component tested:** the same user flow as the load test, one full `http GET <url>` command.
- **Server:** the same local `ThreadingHTTPServer` with a small JSON body.
- **Load generator:** [spike_test.py](spike_test.py) (our script, based on `load_test.py`, that changes the number of active users by phase).
- **Resource monitor:** `psutil` (system CPU %, memory of all `httpie` processes, every 1 s).
- **Chart:** `matplotlib`, from the per-second data in [spike_results.csv](spike_results.csv).

### 2. Configuration

| Phase | Time | Concurrent users |
|---|---|---|
| Baseline | 0-20 s | 1 |
| Spike | 20-40 s | 20 (all start at the same moment, no ramp-up) |
| Recovery | 40-60 s | 1 |

Think time 0. Command: `python courseProjectDocs/performance-testing/spike_test.py 1 20 20`.

Machine: macOS, Apple Silicon, 11 CPU cores, Python 3.13.

### 3. Results

| Metric | Baseline (1 user) | Spike (20 users) | Recovery (1 user) |
|---|---|---|---|
| Requests | 99 | 305 | 95 |
| Errors | 0 | 0 | 0 |
| Throughput | 4.9 req/s | 14.3 req/s | 5.7 req/s |
| Latency avg | 203 ms | 1351 ms | 205 ms |
| Latency p50 | 191 ms | 1323 ms | 194 ms |
| Latency p95 | 298 ms | 1769 ms | 281 ms |
| Latency max | 374 ms | 1998 ms | 423 ms |
| CPU (system) avg | 29% | 98% | 42% |
| Memory (httpie processes) avg / max | 52 MB / 75 MB | 882 MB / 1063 MB | 101 MB / 890 MB |

The recovery memory max is from the first second after the spike, while the last spike requests were still finishing.

**Recovery time:** average latency was back within 20% of the baseline 3 s after the spike ended.

Chart (users, latency, throughput, CPU and memory per second): [spike_chart.png](spike_chart.png)

### 4. Performance finding

**A sudden spike maxes out the CPU right away. HTTPie does not fail, but latency goes up almost 7x and memory goes up about 17x.**

- **Latency jumps at the spike:** average 203 ms to 1351 ms, p95 298 ms to 1769 ms.
- **Throughput does not keep up:** 20x the users gave only 2.9x the throughput (4.9 to 14.3 req/s) because CPU was at 98% for the whole spike. The extra users just wait for CPU, which matches the load test finding that startup imports are CPU-bound.
- **Memory spike:** every `http` call is its own Python process, so memory grows with the number of users, from 52 MB to 882 MB on average and over 1 GB at the peak. On a small CI runner this could run out of memory.
- **Recovers quickly:** 0 errors, latency back to normal in 3 s, and memory back down, so there is no leak.

Recommended improvement: lazy-import heavy modules (same as the load test) to cut CPU and memory per call, and limit scripts that run `http` in parallel to about the number of CPU cores.

## Group contributions

**Leon**

- Load test: wrote `load_test.py`, ran the baseline and 10-user tests, profiled one request
- README and report

**Tenzin**

- Spike test: wrote `spike_test.py`, ran the 1 -> 20 -> 1 user spike, made the chart
- Spike test section of the report and README