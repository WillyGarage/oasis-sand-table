#!/usr/bin/env python3
"""Measure how far the 36-inch table's radius counter has drifted, by touching the centre (/homeradius) from near it.
Run only with the ball within ~10 mm of the centre (e.g. right after an inward whole-table clear). Prints the drift:
the carriage the old counter gave at the moment of the touch, minus where the touch really is (300 steps), in steps and
mm. Positive = the ball was really further in than the counter said. The touch re-homes the radius, so the counter is
exact again afterwards. Log: captures/big-qual/centre_check.jsonl."""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from big_lib import status, get, log
s = status(); m = s['move']
if m['run'] or s['job']['run'] or m['fault'] or not m['arm_homed'] or not m['rad_homed']:
    raise SystemExit('table not ready: %s' % m)
c0 = m['carriage']
if c0 > 1800:
    raise SystemExit('ball is %d steps (%.1f mm) out; the centre touch is only run from within ~10 mm' % (c0, c0 / 160))
print(get('/homeradius'), flush=True)
t = time.time()
while time.time() - t < 120:
    time.sleep(0.5); s = status(); m = s['move']
    if m['home'] != 1 and not m['run']:
        break
went = m['home_went']
d = {'what': 'centre check', 'carriage_before': c0, 'went': went, 'home': m['home'], 'carriage_after': m['carriage'], 'fault': m['fault'],
     'drift_steps': c0 - went - 300, 'drift_mm': round((c0 - went - 300) / 160, 2)}
log(d, 'centre_check')
sys.exit(0 if m['home'] == 2 else 1)
