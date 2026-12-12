#!/usr/bin/env python3
"""Keep drawing random geometric patterns on top of each other on the 36-inch table (Bill, 2026-12-01: "keep making
geometric patterns on top of each other"). No erase between layers. Every layer starts at its outermost
point and ends at the rim, rotated to the ball's present angle, so nothing is dragged across the table between layers.
Families: star polygon, spirograph (inside and outside rolling), rose with fractional petals, twisted polygon tower
(in, then back out with the twist carrying on; it ends at the rim at a different angle). Each layer is checked by tools/big_watch_job.py (stops on any fault).
Stop cleanly: touch captures/geo-layers.stop (exits after the current layer). Log: captures/geo-layers/log.txt.
  geo_layers.py [--max N] [--gap SECONDS] [--seed S] [--dry]"""
import sys, os, math, random, time, json, subprocess, argparse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from big_lib import status, get, ROOT, T
OUT = os.path.join(ROOT, 'captures', 'geo-layers'); STOP = os.path.join(ROOT, 'captures', 'geo-layers.stop')
RMAX = 0.97
RMIN = 0.0135   # the firmware's floor (800 steps = 5 mm at rmax 60,000); Bill 2026-12-02: patterns go to the centre


def line(p, q, per):
    return [(p[0] + (q[0] - p[0]) * s / per, p[1] + (q[1] - p[1]) * s / per) for s in range(per)]


def star(rng):
    while True:
        n = rng.randint(5, 24); k = rng.randint(2, n // 2)
        if math.gcd(n, k) == 1 and math.cos(math.pi * k / n) < 0.75:   # k = n/2 - 1/2 (odd n) passes within a few % of the centre
            break
    v = [(RMAX * math.cos(2 * math.pi * k * i / n), RMAX * math.sin(2 * math.pi * k * i / n)) for i in range(n + 1)]
    pts = sum((line(a, b, 120) for a, b in zip(v, v[1:])), []) + [v[-1]]
    return 'star {%d/%d}' % (n, k), pts


def spiro(rng):
    while True:
        r = rng.randint(2, 9); R = rng.randint(r + 1, 17); outside = rng.random() < 0.35
        if math.gcd(R, r) != 1:
            continue
        lo = rng.uniform(0.0, 0.35)           # inner radius as a fraction of the outer (0: through the centre)
        if outside:
            d = (R + r) * (1 - lo) / (1 + lo)
            f = lambda t: ((R + r) * math.cos(t) - d * math.cos((R + r) / r * t), (R + r) * math.sin(t) - d * math.sin((R + r) / r * t))
            m = R + r + d
        else:
            d = (R - r) * (1 - lo) / (1 + lo)
            f = lambda t: ((R - r) * math.cos(t) + d * math.cos((R - r) / r * t), (R - r) * math.sin(t) - d * math.sin((R - r) / r * t))
            m = R - r + d
        n = min(11000, 900 * r)
        T_ = 2 * math.pi * r
        pts = [f(T_ * i / n) for i in range(n + 1)]
        pts = [(x * RMAX / m, y * RMAX / m) for x, y in pts]
        if outside:
            i0 = max(range(len(pts)), key=lambda i: math.hypot(*pts[i])); pts = pts[i0:] + pts[1:i0 + 1]
        return 'spirograph R%d r%d %s, inner %.2f' % (R, r, 'outside' if outside else 'inside', lo), pts


def rose(rng):
    q = rng.choice([1, 1, 2, 3, 4]); p = rng.randint(3, 13)
    while math.gcd(p, q) != 1:
        p += 1
    lo = rng.uniform(0.0, 0.5); a = (RMAX + lo) / 2; b = (RMAX - lo) / 2
    n = min(11000, 1500 * q)
    pts = []
    for i in range(n + 1):
        th = 2 * math.pi * q * i / n
        rho = a + b * math.cos(p / q * th)
        pts.append((rho * math.cos(th), rho * math.sin(th)))
    return 'rose %d/%d, inner %.2f' % (p, q, lo), pts


def tower(rng):
    sides = rng.choice([3, 4, 5, 6]); N = rng.randint(10, 18); tw = rng.uniform(2, 6) * rng.choice([-1, 1])
    r0 = rng.uniform(0.03, 0.35); per = 30
    def poly(r, rot):
        v = [(r * math.cos(rot + 2 * math.pi * i / sides), r * math.sin(rot + 2 * math.pi * i / sides)) for i in range(sides + 1)]
        return sum((line(a, b, per) for a, b in zip(v, v[1:])), [])
    pts = []
    for k in range(N):                         # outside in
        pts += poly(RMAX - (RMAX - r0) * k / (N - 1), math.radians(tw * k))
    for k in range(N - 2, -1, -1):             # back out, the twist carrying on, so the arms cross the inbound ones
        pts += poly(RMAX - (RMAX - r0) * k / (N - 1), math.radians(tw * (2 * N - 2 - k)))
    pts += poly(RMAX, math.radians(tw * (2 * N - 2)))[:1]
    return 'tower of %d %s-gons, twist %.1f deg' % (N, sides, tw), pts


FAMILIES = [star, spiro, spiro, rose, tower]


def to_thr(pts, start):
    th0 = math.atan2(pts[0][1], pts[0][0]); out, prev = [], None
    for x, y in pts:
        th = math.atan2(y, x) - th0 + start
        if prev is not None:
            while th - prev > math.pi: th -= 2 * math.pi
            while th - prev < -math.pi: th += 2 * math.pi
        prev = th
        out.append('%.5f %.5f' % (th, min(RMAX + 0.005, max(RMIN, math.hypot(x, y)))))
    return '\n'.join(out) + '\n'


def logline(s):
    s = time.strftime('%Y-%m-%d %H:%M:%S ') + s
    print(s, flush=True); open(os.path.join(OUT, 'log.txt'), 'a').write(s + '\n')


ap = argparse.ArgumentParser(); ap.add_argument('--max', type=int, default=0); ap.add_argument('--gap', type=float, default=5)
ap.add_argument('--vball', type=float, default=150, help='ball speed for these layers (mm/s); the old value is put back on exit')
ap.add_argument('--seed', type=int); ap.add_argument('--dry', action='store_true'); a = ap.parse_args()
os.makedirs(OUT, exist_ok=True)
rng = random.Random(a.seed if a.seed is not None else time.time())
# 2026-12-01 23:32: layer 28 (hexagon tower) at 200 mm/s tripped the arm stall alarm (fault 3) mid-edge at 94 mm from the centre,
# where a sideways line is almost all arm: 200 mm/s there is ~13,000 arm steps/s, over sand piled up by 27 layers.
# The counters matched the pattern to 3 steps, so nothing was lost. Slower layers keep the arm under ~10,000 steps/s there.
old_v = status()['cfg']['vball']
if not a.dry:
    get('/cfg?vball=%g' % a.vball)
import atexit
atexit.register(lambda: a.dry or get('/cfg?vball=%g' % old_v))
n = 0; last = None; RESUMES = [0]
while True:
    if os.path.exists(STOP):
        os.remove(STOP); logline('stop file: done after %d layers' % n); break
    fam = rng.choice([f for f in FAMILIES if f is not last] or FAMILIES); last = fam
    name, pts = fam(rng)
    s = status(); m = s['move']
    if m['fault'] or m['run'] or s['job']['run']:
        logline('table not ready, stopping: %s' % json.dumps(m)); sys.exit(1)
    start = (-m['a'] * 2 * math.pi / 38400) % (2 * math.pi)
    body = to_thr(pts, start)
    fn = os.path.join(OUT, time.strftime('%m%d-%H%M%S-') + fam.__name__ + '.thr'); open(fn, 'w').write('# %s\n' % name + body)
    logline('layer %d: %s (%d points) %s' % (n + 1, name, body.count('\n'), fn))
    if a.dry:
        n += 1
        if a.max and n >= a.max: break
        continue
    up = urllib.request.urlopen(urllib.request.Request(T + '/thr', data=body.encode(), headers={'Content-Type': 'text/plain'}, method='POST'), timeout=60).read().decode()
    rep = get('/play')
    if 'playing' not in rep:
        logline('play refused: %s / %s' % (up, rep)); sys.exit(1)
    t0 = time.time(); time.sleep(1)
    rows = body.splitlines(); base = 0; tries = 0
    while True:
        r = subprocess.run(['python3', os.path.join(HERE, 'big_watch_job.py'), '5'], capture_output=True, text=True)
        try:   # stall-sensor samples of this move (radius/arm speed and reading), to re-measure the free values in sand
            sgd = json.loads(get('/sg', timeout=20))
            open(os.path.join(OUT, 'sg.jsonl'), 'a').write(json.dumps({'t': time.strftime('%F %T'), 'layer': name, 'exit': r.returncode, 'n': sgd['n'], 's': sgd['s']}) + '\n')
        except Exception as e:
            logline('  (could not read /sg: %s)' % e)
        logline('  %s (%.1f min)' % ((r.stdout.strip().splitlines() or ['?'])[-1], (time.time() - t0) / 60))
        if not r.returncode:
            break
        # Resume after a stall alarm (fault 2/3) only if nothing points to lost steps: homed, the last arm sensor check
        # within 20 steps, and the radius counter where the pattern says the ball is (within 1.5 mm). Any other fault,
        # or a third alarm in one layer, or ten in a run, ends the run. 2026-12-02: two alarms in 38 layers, both with
        # the counters on the pattern; the arm sensor check (fault 1) still catches real slips at the next pass.
        s = status(); m, j = s['move'], s['job']
        pt = base + j['pt']
        # the job's point counter is the point the ball is heading for, so the ball lies on the segment from the one before
        ra = float(rows[max(0, min(pt, len(rows) - 1) - 1)].split()[1]) * s['cfg']['rmax']
        rb = float(rows[min(pt, len(rows) - 1)].split()[1]) * s['cfg']['rmax']
        off = max(0.0, min(ra, rb) - m['carriage'], m['carriage'] - max(ra, rb))
        want = rb
        ok = (m['fault'] in (2, 3) and m['arm_homed'] and m['rad_homed'] and abs(m['slip_err']) <= 20 and off < 240
              and tries < 2 and RESUMES[0] < 10 and not m['run'])
        logline('  fault %d at point %d: carriage %d, pattern segment %.0f-%.0f, last arm check %d -> %s'
                % (m['fault'], pt, m['carriage'], ra, rb, m['slip_err'], 'resume' if ok else 'STOP'))
        if not ok:
            logline('stopped: watcher exit %d' % r.returncode); sys.exit(1)
        tries += 1; RESUMES[0] += 1; base = max(0, pt - 3)
        get('/fault?clear=1'); time.sleep(2)
        rest = '\n'.join(rows[base:]) + '\n'
        urllib.request.urlopen(urllib.request.Request(T + '/thr', data=rest.encode(), headers={'Content-Type': 'text/plain'}, method='POST'), timeout=60).read()
        rep = get('/play')
        if 'playing' not in rep:
            logline('play refused on resume: %s' % rep); sys.exit(1)
        time.sleep(1)
    n += 1
    if a.max and n >= a.max:
        logline('done: %d layers' % n); break
    time.sleep(a.gap)
