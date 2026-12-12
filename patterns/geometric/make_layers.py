#!/usr/bin/env python3
"""Geometric layers drawn on top of each other (no erase between): a 16-point star, a 12-lobe spirograph, a 9-petal
flower. Each starts and ends at its outermost point, rotated so it begins at angle START (radians, the ball's present
angle), so the ball never crosses the table between layers.
  make_layers.py START OUTDIR"""
import math, sys, os
start, outdir = float(sys.argv[1]), sys.argv[2]
os.makedirs(outdir, exist_ok=True)
RMAX = 0.97


def chords(verts, per=120):
    pts = []
    for (x0, y0), (x1, y1) in zip(verts, verts[1:]):
        pts += [(x0 + (x1 - x0) * s / per, y0 + (y1 - y0) * s / per) for s in range(per)]
    return pts + [verts[-1]]


def star(n=16, k=7):
    return chords([(RMAX * math.cos(2 * math.pi * k * i / n), RMAX * math.sin(2 * math.pi * k * i / n)) for i in range(n + 1)])


def spiro(R=12, r=7, d=4, n=4000):
    T = 2 * math.pi * r
    s = RMAX / ((R - r) + d)
    return [(s * ((R - r) * math.cos(t) + d * math.cos((R - r) / r * t)), s * ((R - r) * math.sin(t) - d * math.sin((R - r) / r * t)))
            for t in (T * i / n for i in range(n + 1))]


def flower(k=9, n=3000):
    pts = []
    for i in range(n + 1):
        th = 2 * math.pi * i / n
        rho = 0.565 + 0.405 * math.cos(k * th)
        pts.append((rho * math.cos(th), rho * math.sin(th)))
    return pts


def write(name, pts):
    th0 = math.atan2(pts[0][1], pts[0][0])
    out, prev = [], None
    for x, y in pts:
        th = math.atan2(y, x) - th0 + start
        if prev is not None:
            while th - prev > math.pi: th -= 2 * math.pi
            while th - prev < -math.pi: th += 2 * math.pi
        prev = th
        out.append('%.5f %.5f' % (th, max(0.03, math.hypot(x, y))))
    open(os.path.join(outdir, name), 'w').write('\n'.join(out) + '\n')
    print(name, len(out), 'points, rho min %.3f' % min(math.hypot(*p) for p in pts))


write('1-star.thr', star())
write('2-spirograph.thr', spiro())
write('3-flower.thr', flower())
