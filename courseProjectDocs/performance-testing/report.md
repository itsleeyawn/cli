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

### 5. Group contributions

**Leon**

- Load test: wrote `load_test.py`, ran the baseline and 10-user tests, profiled one request
- README and report

**Tenzin**

- TODO
