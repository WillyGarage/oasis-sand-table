#!/usr/bin/env python3
"""Twisted squares: N squares from the centre to the rim, each turned TWIST degrees more than the last, so their
corners trace four curving arms. Starts near the centre (where an inward spiral leaves the ball), ends at the rim.
Straight edges are sampled densely because .thr joins points with straight lines in (theta, rho)."""
import math, sys
N, TWIST, R0, R1, SEG = 30, 3.0, 0.07, 0.985, 40
pts = []
for k in range(N):
    r = R0 + (R1 - R0) * k / (N - 1)
    rot = math.radians(TWIST * k)
    verts = [(r * math.cos(rot + i * math.pi / 2), r * math.sin(rot + i * math.pi / 2)) for i in range(5)]
    for i in range(4):
        (x0, y0), (x1, y1) = verts[i], verts[i + 1]
        for s in range(SEG + (1 if i == 3 else 0)):
            t = s / SEG
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
out, prev = [], None
for x, y in pts:
    th = math.atan2(y, x)
    if prev is not None:                       # unwrap so theta is continuous
        while th - prev > math.pi: th -= 2 * math.pi
        while th - prev < -math.pi: th += 2 * math.pi
    prev = th
    out.append('%.5f %.5f' % (th, math.hypot(x, y)))
open(sys.argv[1] if len(sys.argv) > 1 else 'twisted_squares.thr', 'w').write('# twisted squares %d x %.1f deg\n' % (N, TWIST) + '\n'.join(out) + '\n')
print(len(out), 'points, rho', min(math.hypot(*p) for p in pts), max(math.hypot(*p) for p in pts))
