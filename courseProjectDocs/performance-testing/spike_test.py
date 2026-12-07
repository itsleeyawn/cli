"""Spike test: a few users, then a sudden jump in users, then back down.

Usage: python spike_test.py [base_users] [spike_users] [seconds_per_phase]
Saves spike_results.csv and spike_chart.png in this folder.
"""
import csv
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

BASE = int(sys.argv[1]) if len(sys.argv) > 1 else 1
SPIKE = int(sys.argv[2]) if len(sys.argv) > 2 else 20
PHASE = int(sys.argv[3]) if len(sys.argv) > 3 else 20
DURATION = 3 * PHASE
PHASES = [('baseline', 0, PHASE), ('spike', PHASE, 2 * PHASE),
          ('recovery', 2 * PHASE, DURATION)]
HTTP = [sys.executable, '-m', 'httpie']
OUT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{server.server_address[1]}/'

results = []  # (start, finish, latency, ok)
samples = []  # (time, cpu %, memory mb, users)
lock = threading.Lock()
start = time.time()
stop = start + DURATION


def active_users(now):
    elapsed = now - start
    return SPIKE if PHASE <= elapsed < 2 * PHASE else BASE


def user(i):
    # only send requests if this user is active in the current phase
    while time.time() < stop:
        if i >= active_users(time.time()):
            time.sleep(0.02)
            continue

        t0 = time.time()
        rc = subprocess.run(HTTP + ['--ignore-stdin', '--timeout=10', 'GET', url],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL).returncode
        t1 = time.time()

        with lock:
            results.append((t0 - start, t1 - start, t1 - t0, rc == 0))


def monitor():
    psutil.cpu_percent()

    while time.time() < stop:
        time.sleep(1)
        rss = 0

        for p in psutil.process_iter(['cmdline', 'memory_info']):
            try:
                cmd = p.info['cmdline'] or []
                if 'httpie' in cmd and p.info['memory_info']:
                    rss += p.info['memory_info'].rss
            except psutil.Error:
                pass

        now = time.time()
        samples.append((now - start, psutil.cpu_percent(), rss / 2**20,
                        active_users(now)))


threading.Thread(target=monitor, daemon=True).start()
with ThreadPoolExecutor(SPIKE) as pool:
    for i in range(SPIKE):
        pool.submit(user, i)
server.shutdown()


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p / 100))]


print(f'Spike test: {BASE} -> {SPIKE} -> {BASE} users, {PHASE}s per phase')
print(f'{"phase":9} {"users":>5} {"reqs":>5} {"err":>4} {"req/s":>6} '
      f'{"avg":>5} {"p50":>5} {"p95":>5} {"max":>5} {"cpu%":>5} {"memMB":>6} {"maxMB":>6}')
phase_stats = {}

for name, lo, hi in PHASES:
    # count each request in the phase it started in
    rs = [r for r in results if lo <= r[0] < hi]
    ss = [s for s in samples if lo < s[0] <= hi]
    lat = [r[2] * 1000 for r in rs]
    done = [r for r in results if lo <= r[1] < hi]
    stats = dict(
        users=SPIKE if name == 'spike' else BASE,
        reqs=len(rs), errors=sum(1 for r in rs if not r[3]),
        rps=len(done) / (hi - lo),
        avg=statistics.mean(lat), p50=pct(lat, 50), p95=pct(lat, 95), max=max(lat),
        cpu=statistics.mean(s[1] for s in ss),
        mem=statistics.mean(s[2] for s in ss), mem_max=max(s[2] for s in ss),
    )
    phase_stats[name] = stats
    print(f'{name:9} {stats["users"]:5d} {stats["reqs"]:5d} {stats["errors"]:4d} '
          f'{stats["rps"]:6.1f} {stats["avg"]:5.0f} {stats["p50"]:5.0f} '
          f'{stats["p95"]:5.0f} {stats["max"]:5.0f} {stats["cpu"]:5.0f} '
          f'{stats["mem"]:6.0f} {stats["mem_max"]:6.0f}')

# how long after the spike until latency is back near baseline (within 20%)
limit = phase_stats['baseline']['avg'] * 1.2
recovered = None

for sec in range(2 * PHASE, DURATION):
    lat = [r[2] * 1000 for r in results if sec <= r[1] < sec + 1]
    if lat and statistics.mean(lat) <= limit:
        recovered = sec - 2 * PHASE + 1
        break

print(f'Recovery: latency back within 20% of baseline after '
      f'{recovered if recovered is not None else "more than " + str(PHASE)} s')

# one row per second for the csv and chart
rows = []

for sec in range(DURATION):
    fin = [r for r in results if sec <= r[1] < sec + 1]
    smp = [s for s in samples if sec < s[0] <= sec + 1]
    rows.append(dict(
        second=sec + 1,
        users=active_users(start + sec + 0.5),
        completed=len(fin),
        avg_latency_ms=round(statistics.mean(r[2] for r in fin) * 1000) if fin else '',
        cpu_percent=round(smp[0][1]) if smp else '',
        memory_mb=round(smp[0][2]) if smp else '',
    ))

with open(OUT / 'spike_results.csv', 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(f'Wrote {OUT / "spike_results.csv"}')

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
except ImportError:
    print('matplotlib not installed, skipping chart')
    sys.exit(0)

x = [r['second'] for r in rows]


def series(key):
    return [r[key] if r[key] != '' else None for r in rows]


fig, axes = plt.subplots(4, 1, figsize=(9, 9), sharex=True)
panels = [('users', 'Active users'), ('avg_latency_ms', 'Avg latency (ms)'),
          ('completed', 'Throughput (req/s)'), ('cpu_percent', 'CPU (%)')]

for ax, (key, label) in zip(axes, panels):
    ax.plot(x, series(key), color='#2a6fdb', linewidth=1.6)
    ax.set_ylabel(label)
    ax.grid(alpha=0.3)

    for lo in (PHASE, 2 * PHASE):
        ax.axvline(lo, color='#999999', linestyle='--', linewidth=1)

ax2 = axes[3].twinx()
ax2.plot(x, series('memory_mb'), color='#d9822b', linewidth=1.4)
ax2.set_ylabel('Memory (MB)', color='#d9822b')
axes[-1].set_xlabel('Time (s)   |   baseline | spike | recovery')
fig.suptitle(f'HTTPie spike test: {BASE} -> {SPIKE} -> {BASE} users')
fig.tight_layout()
fig.savefig(OUT / 'spike_chart.png', dpi=120)
print(f'Wrote {OUT / "spike_chart.png"}')