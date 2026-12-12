#!/usr/bin/env python3
"""Drawing a picture or a face with as little retracing as possible (Chinese-postman tour instead of out-and-back).

    walk(strokes, entry, kind) -> [(kind, polyline)]      same contract as sand_update_plan.item_walk and face_route.face_walk:
                                                          one continuous path that starts AND ends at `entry`; pieces are
                                                          labelled `kind` (new line), 'retrace' (over a line already drawn,
                                                          on exactly the same points) or 'bridge' (a stray line longer than HOP)
    report(seq) -> dict(ink_mm, retrace_mm, bridge_mm)    design mm

Why (2026-11-26, Bill: "the images (and maybe the faces too) seem to have a lot of overdrawn lines, sometimes multiple
redraws"): sand_update_plan.item_walk tours an item from its entry point and RETURNS to it, moving between strokes only by
retracing, so nearly every branch is drawn out and back (live plan, 2026-11-26: pictures 106% of their ink retraced, faces
57% even with face_route.face_walk).  On the real table a retrace does not land exactly in the first groove: Bill's photos
of 2026-11-26 show doubled, offset grooves and bumps at corners on retraced pictures (cause not measured).

How (the textbook route-inspection / "Chinese postman" tour, with short invisible hops):
  1. every stroke becomes a chain of points about STEP apart (original vertices kept); a closed stroke closes on itself;
  2. pieces that do not touch are connected the cheapest way: a hop (<= HOP, about 0.6 of a groove: it vanishes inside
     the two grooves it joins) or, only when nothing is that close, a bridge (a visible stray line, the shortest one);
  3. a closed tour must leave every point as often as it arrives, so the loose ends (odd points) are paired up by a
     minimum-cost perfect matching over shortest paths; a pair is joined by retracing along the drawing or by a hop,
     whichever is cheaper.  Only those paths are drawn twice.  A closed outline costs nothing; a lone spur costs its own
     length once (it has to be drawn out and back, there is no other way off its tip);
  4. one Euler circuit from the entry walks it all, keeping as straight as it can at every junction.
Every retrace runs over the very same points as the first pass (same .thr points, same interpolation on the table).
Measured in simulation on the 6 guests in the live plan (2026-11-26 16:40 PT, physical mm, real turns through the driver's
build_with_fallback, all checks passing): pictures drawn twice 3728 -> 785 mm (75% -> 16% of their line), stray joins
866 -> 381 mm; faces 4073 -> 1576 mm (71% -> 27%), stray joins 197 -> 99 mm; lines drawn 3+ times ~740 -> <20 mm; each turn
15-26 s shorter.  Same pictures, sizes and places.
Pure numpy/scipy/networkx (the driver's python has them).
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

STEP = 1.0                # design mm between graph points
HOP = 5.7                 # design mm (6 mm on the table): longest join that hides inside the two grooves (face_route.HOP_MM)
CLOSE = 0.3               # a stroke whose ends are this close is closed
HOP_W, HOP_FIX = 2.0, 3.0     # cost of a hop (per mm, plus per hop) against 1 per mm of retrace: a hop must save more than
                              # twice its length + 3 mm of retrace.  Cheaper hops (1.15, 0.4) cut face retrace a further 13%
                              # but use 2.3x as many hops (37 vs 16 on the 6 live faces), and each hop leaves a small bump
                              # across the ridge between the two lines it joins (the simulation shows them)
BRIDGE_FIX, BRIDGE_W = 1000.0, 10.0


def _dens(pl, step):
    pl = np.asarray(pl, float)
    keep = np.r_[True, np.hypot(*np.diff(pl, axis=0).T) > 1e-6]
    pl = pl[keep]
    out = [pl[:1]]
    for a, b in zip(pl[:-1], pl[1:]):
        n = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(1, n + 1)[:, None] / n))
    return np.vstack(out)


def _plen(pl):
    pl = np.asarray(pl, float)
    return float(np.hypot(*np.diff(pl, axis=0).T).sum()) if len(pl) > 1 else 0.0


class _G:
    """points P (stroke points, maybe the entry); required edges (the strokes, ~1 mm pieces); optional edges (hops)."""

    def __init__(self, strokes, entry, step):
        P, req, sid, arc = [], [], [], []
        for k, s in enumerate(strokes):
            s = _dens(s, step)
            if len(s) < 2:
                continue
            closed = len(s) > 3 and np.hypot(*(s[0] - s[-1])) < CLOSE
            if closed:
                s = s[:-1]
            a = len(P)
            P += list(s)
            sid += [k] * len(s)
            arc += list(np.r_[0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))])
            req += [(a + i, a + i + 1) for i in range(len(s) - 1)]
            if closed:
                req.append((a + len(s) - 1, a))
        P = np.array(P, float).reshape(-1, 2)
        sid, arc = np.array(sid, int), np.array(arc, float)
        d = np.hypot(*(P - entry).T) if len(P) else np.array([np.inf])
        if len(P) and d.min() < 0.05:
            self.entry = int(d.argmin())
        else:                                     # the entry is off the drawing: its own point, joined in step 2
            P = np.vstack([P, entry])
            sid, arc = np.r_[sid, -1], np.r_[arc, 0.0]
            self.entry = len(P) - 1
        self.P, self.sid, self.arc, self.req = P, sid, arc, req
        self.n = len(P)

    def hops(self, r):
        """candidate hops (i, j, length, cost): point pairs closer than r that are not simply neighbours along one stroke"""
        tree = cKDTree(self.P)
        pr = tree.query_pairs(r, output_type='ndarray')
        if not len(pr):
            return np.zeros((0, 2), int), np.zeros(0), np.zeros(0)
        i, j = pr[:, 0], pr[:, 1]
        d = np.hypot(*(self.P[i] - self.P[j]).T)
        si, sj = self.sid[i], self.sid[j]
        same = (si == sj) & (si >= 0)
        along = np.abs(self.arc[i] - self.arc[j])
        # same stroke: only worth it across a bend (the way round is much longer than the hop)
        ok = ~same | (along > 2.0 * d + 2.0)
        return pr[ok], d[ok], d[ok] * HOP_W + HOP_FIX


def _length(P, e):
    return float(np.hypot(*(P[e[0]] - P[e[1]])))


def walk(strokes, entry, kind, hop=HOP, step=STEP):
    """See the module note."""
    entry = np.asarray(entry, float)
    strokes = [np.asarray(s, float) for s in strokes if len(s) >= 2]
    if not strokes:
        return []
    g = _G(strokes, entry, step)
    P, n = g.P, g.n
    req = g.req
    hp, _, hc = g.hops(hop)

    # ---- 2. connect the pieces (Kruskal over pieces; cheapest join between two pieces = shortest hop, else shortest bridge)
    sel = []                                                  # extra edges walked once at least: (i, j)
    if req:
        a = np.array(req)
        m = coo_matrix((np.ones(len(a)), (a[:, 0], a[:, 1])), shape=(n, n))
        ncomp, lab = connected_components(m, directed=False)
    else:
        ncomp, lab = n, np.arange(n)
    if ncomp > 1:
        cand = {}
        for (i, j), c in zip(hp, hc):
            ci, cj = lab[i], lab[j]
            if ci != cj:
                key = (min(ci, cj), max(ci, cj))
                if key not in cand or c < cand[key][0]:
                    cand[key] = (c, int(i), int(j))
        # pieces with no hop to anything: the shortest bridge to any other piece
        for c0 in range(ncomp):
            if any(c0 in k for k in cand):
                continue
            ins = np.where(lab == c0)[0]
            outs = np.where(lab != c0)[0]
            dd, kk = cKDTree(P[outs]).query(P[ins])
            q = int(np.argmin(dd))
            i, j = int(ins[q]), int(outs[kk[q]])
            key = (min(c0, lab[j]), max(c0, lab[j]))
            cand[key] = (BRIDGE_FIX + BRIDGE_W * float(dd[q]), i, j)
        parent = list(range(ncomp))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for (ci, cj), (c, i, j) in sorted(cand.items(), key=lambda kv: kv[1][0]):
            a_, b_ = find(ci), find(cj)
            if a_ != b_:
                parent[a_] = b_
                sel.append((i, j))
        roots = {find(c) for c in range(ncomp)}
        while len(roots) > 1:                                   # hop-linked groups that still do not meet: bridge them
            r0 = sorted(roots)[0]
            ins = np.array([v for v in range(n) if find(lab[v]) == r0])
            outs = np.array([v for v in range(n) if find(lab[v]) != r0])
            dd, kk = cKDTree(P[outs]).query(P[ins])
            q = int(np.argmin(dd))
            i, j = int(ins[q]), int(outs[kk[q]])
            parent[find(lab[i])] = find(lab[j])
            sel.append((i, j))
            roots = {find(c) for c in range(ncomp)}

    # ---- 3. pair the odd points (minimum-cost perfect matching over shortest paths: retrace at 1/mm, hops at HOP_W/mm + HOP_FIX)
    base = [(i, j) for i, j in req] + sel
    deg = np.zeros(n, int)
    for i, j in base:
        deg[i] += 1
        deg[j] += 1
    odd = np.where(deg % 2 == 1)[0]
    etype = {}
    for i, j in req:
        etype[(min(i, j), max(i, j))] = 'draw'
    for i, j in sel:
        etype[(min(i, j), max(i, j))] = 'join'
    extra = {}                                                 # edge key -> extra pass (mod 2)
    if len(odd):
        best = {}                                              # cheapest of parallel edges (scipy would add them up)

        def put(i, j, w, t):
            k = (min(i, j), max(i, j))
            if k not in best or w < best[k][0]:
                best[k] = (w, t)
        for i, j in base:
            put(i, j, max(_length(P, (i, j)), 1e-6), etype[(min(i, j), max(i, j))])
        for (i, j), c in zip(hp, hc):
            put(int(i), int(j), max(float(c), 1e-6), 'hop')
        ks = list(best)
        wi = np.array([k[0] for k in ks]); wj = np.array([k[1] for k in ks]); ww = np.array([best[k][0] for k in ks])
        M = coo_matrix((np.r_[ww, ww], (np.r_[wi, wj], np.r_[wj, wi])), shape=(n, n)).tocsr()
        dist, pred = dijkstra(M, indices=odd, return_predecessors=True)
        import networkx as nx
        K = nx.Graph()
        for a_ in range(len(odd)):
            for b_ in range(a_ + 1, len(odd)):
                w = dist[a_, odd[b_]]
                if np.isfinite(w):
                    K.add_edge(a_, b_, weight=float(w))
        for a_, b_ in nx.min_weight_matching(K):
            v = int(odd[b_])
            src = int(odd[a_])
            while v != src:
                u_ = int(pred[a_, v])
                k = (min(u_, v), max(u_, v))
                extra[k] = extra.get(k, 0) ^ 1
                etype.setdefault(k, best[k][1])
                v = u_
    # ---- 4. the multigraph and its Euler circuit
    E = [(i, j) for i, j in req] + [(i, j) for i, j in sel] + [k for k, c in extra.items() if c]
    adj = [[] for _ in range(n)]
    for t, (i, j) in enumerate(E):
        adj[i].append(t)
        adj[j].append(t)
    used = np.zeros(len(E), bool)

    def other(t, v):
        i, j = E[t]
        return j if v == i else i

    stack = [(g.entry, -1, np.zeros(2))]
    circ = []
    while stack:
        v, t_in, dirv = stack[-1]
        cands = [t for t in adj[v] if not used[t]]
        if cands:
            if len(cands) > 1 and np.hypot(*dirv) > 0:            # keep as straight as possible at a junction
                def score(t):
                    dv = P[other(t, v)] - P[v]
                    nv = np.hypot(*dv)
                    return -(dv @ dirv) / (nv * np.hypot(*dirv) + 1e-9) if nv > 0 else 0.0
                t = min(cands, key=score)
            else:
                t = cands[0]
            used[t] = True
            w = other(t, v)
            stack.append((w, t, P[w] - P[v]))
        else:
            stack.pop()
            circ.append((v, t_in))
    circ = circ[::-1]                                          # (node, edge used to arrive), first = (entry, -1)
    assert used.all() and circ[0][0] == g.entry and circ[-1][0] == g.entry, 'item_route: tour does not close'

    # ---- labels: the first pass over a place draws it, later passes retrace exactly the same points
    seen = set()
    seq = []
    prev = circ[0][0]
    for v, t in circ[1:]:
        i, j = E[t]
        grp = (min(i, j), max(i, j))
        typ = etype[grp]
        L = float(np.hypot(*(P[v] - P[prev])))
        if grp in seen:
            k_ = 'retrace'
        elif typ == 'draw':
            k_ = kind
        else:                                                  # a hop or bridge walked for the first time
            k_ = kind if L <= hop + 1e-6 else 'bridge'
        seen.add(grp)
        if seq and seq[-1][0] == k_:
            seq[-1][1].append(P[v])
        else:
            seq.append((k_, [P[prev], P[v]]))
        prev = v
    return [(k_, np.array(pl)) for k_, pl in seq if len(pl) >= 2]


def report(seq, hop=HOP):
    """-> dict(ink_mm, retrace_mm, bridge_mm) in design mm (short hops are counted in ink_mm)"""
    out = dict(ink_mm=0.0, retrace_mm=0.0, bridge_mm=0.0)
    for k, pl in seq:
        L = _plen(pl)
        if k == 'retrace':
            out['retrace_mm'] += L
        elif k == 'bridge':
            out['bridge_mm'] += L
        else:
            out['ink_mm'] += L
    return {k: round(v, 1) for k, v in out.items()}

