"""Load test: run `http GET` with N concurrent users against a local server.

Usage: python load_test.py [users] [seconds]
"""
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil

USERS = int(sys.argv[1]) if len(sys.argv) > 1 else 10
DURATION = int(sys.argv[2]) if len(sys.argv) > 2 else 60
HTTP = [sys.executable, '-m', 'httpie']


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

results = []  # (finish_time, latency_s, ok)
samples = []  # (time, cpu_percent, rss_mb)
lock = threading.Lock()
start = time.time()
stop = start + DURATION


def user():
    while time.time() < stop:
        t0 = time.time()
        rc = subprocess.run(HTTP + ['--ignore-stdin', 'GET', url],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL).returncode
        t1 = time.time()

        with lock:
            results.append((t1 - start, t1 - t0, rc == 0))


def monitor():
    psutil.cpu_percent()

    while time.time() < stop:
        time.sleep(1)
        rss = 0

        for p in psutil.process_iter(['cmdline', 'memory_info']):
            cmd = p.info['cmdline'] or []
            if 'httpie' in cmd and p.info['memory_info']:
                rss += p.info['memory_info'].rss

        samples.append((time.time() - start, psutil.cpu_percent(), rss / 2**20))


threading.Thread(target=monitor, daemon=True).start()
with ThreadPoolExecutor(USERS) as pool:
    for _ in range(USERS):
        pool.submit(user)

lat = sorted(r[1] * 1000 for r in results)
errors = sum(1 for r in results if not r[2])
q = statistics.quantiles(lat, n=100)

print(f'Users: {USERS}, duration: {DURATION}s, requests: {len(lat)}, errors: {errors}')
print(f'Throughput: {len(lat) / DURATION:.1f} req/s')
print(f'Latency ms: min {lat[0]:.0f}, avg {statistics.mean(lat):.0f}, '
      f'p50 {q[49]:.0f}, p95 {q[94]:.0f}, p99 {q[98]:.0f}, max {lat[-1]:.0f}')
print(f'CPU % (system): avg {statistics.mean(s[1] for s in samples):.0f}, '
      f'max {max(s[1] for s in samples):.0f}')
print(f'Memory MB (all httpie processes): avg {statistics.mean(s[2] for s in samples):.0f}, '
      f'max {max(s[2] for s in samples):.0f}')
print('\nPer 10 s window: time, requests, req/s, avg latency ms, CPU %, memory MB')

for w in range(0, DURATION, 10):
    rs = [r[1] for r in results if w <= r[0] < w + 10]
    ss = [s for s in samples if w <= s[0] < w + 10]
    
    if rs and ss:
        print(f'{w:3d}-{w + 10:<3d}s  {len(rs):5d}  {len(rs) / 10:6.1f}  '
              f'{statistics.mean(rs) * 1000:6.0f}  '
              f'{statistics.mean(s[1] for s in ss):5.0f}  '
              f'{statistics.mean(s[2] for s in ss):6.0f}')
server.shutdown()
