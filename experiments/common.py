"""Shared helpers for the alternatives study.

Everything here reuses the student's own run.py (parse_input, is_legal_move,
dijkstra, traceback, format_routes) so the baseline is exactly the submitted router.
The experiments add instrumentation and the alternative methods; run.py is unchanged.
"""
import heapq
import itertools
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import run  # noqa: E402  (the submitted router)
import grade  # noqa: E402  (the course checker, used to verify legality)

TESTS = os.path.join(ROOT, "tests", "maze", "visible")
RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(RESULTS, exist_ok=True)

MOVES = {1: [(1, 0, 1), (-1, 0, 1), (0, 0, 2)],
         2: [(0, 1, 2), (0, -1, 2), (0, 0, 1), (0, 0, 3)],
         3: [(1, 0, 3), (-1, 0, 3), (0, 0, 2)]}


# ---------------------------------------------------------------- searches

def search_dijkstra(grid, tree, target, forbidden, v12, v23):
    """The submitted Dijkstra + traceback. Returns (branch or None, labelled points)."""
    dist = run.dijkstra(grid, tree, forbidden, v12, v23)
    if target not in dist:
        return None, len(dist)
    return run.traceback(target, tree, grid, dist, v12, v23), len(dist)


def astar_h(p, target, via_cost):
    """Admissible lower bound on the cost from p to target (target is on M1).
    Wire steps: |dx| + |dy|.  Vias: at least |l - 1| to get back to M1, and a
    net on M1 that must change y has to visit M2 and come back (2 vias)."""
    x, y, l = p
    tx, ty, _ = target
    dx, dy = abs(x - tx), abs(y - ty)
    vias = l - 1
    if l == 1 and dy:
        vias = 2
    return dx + dy + via_cost * vias


def search_astar(grid, tree, target, forbidden, v12, v23, lee_traceback=False):
    """A* from every tree point toward one target pin, same moves and costs as
    the router.  Stops when the target is taken off the queue.  The path is
    rebuilt from parent pointers (cost-optimal, but ties may differ from the
    N-E-S-W-Up-Down traceback rule)."""
    vc = grid["via_cost"]
    g, parent, pq = {}, {}, []
    for p in tree:
        g[p] = 0
        parent[p] = None
        heapq.heappush(pq, (astar_h(p, target, vc), 0, p))
    closed = set()
    while pq:
        f, cost, p = heapq.heappop(pq)
        if p in closed or cost > g[p]:
            continue
        closed.add(p)
        if p == target and lee_traceback:
            # labels of closed points are exact, so the submitted traceback
            # (N, E, S, W, Up, Down) can run on them
            exact = {q: g[q] for q in closed}
            try:
                return run.traceback(target, tree, grid, exact, v12, v23), len(g)
            except RuntimeError:
                pass  # a needed predecessor was never closed: fall back to parents
        if p == target:
            path = []
            while p is not None:
                path.append(p)
                p = parent[p]
            return path[::-1], len(g)
        x, y, l = p
        for dx, dy, ln in MOVES[l]:
            q = (x + dx, y + dy, ln)
            if not run.is_legal_move(grid, x, q[0], y, q[1], l, ln, forbidden, v12, v23):
                continue
            nc = cost + (vc if ln != l else 1)
            if nc < g.get(q, float("inf")):
                g[q] = nc
                parent[q] = p
                heapq.heappush(pq, (nc + astar_h(q, target, vc), nc, q))
    return None, len(g)


def search_astar_lee(grid, tree, target, forbidden, v12, v23):
    """A* labels + the submitted Lee traceback rule."""
    return search_astar(grid, tree, target, forbidden, v12, v23, lee_traceback=True)


# ---------------------------------------------------------------- pin orders

def pins_file(pins):
    return list(pins)


def pins_mst(pins):
    """Prim's order from the first pin: join next the pin closest (Manhattan)
    to any pin already joined."""
    left, done = list(pins[1:]), [pins[0]]
    while left:
        best = min(left, key=lambda q: min(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p in done))
        left.remove(best)
        done.append(best)
    return done


# ---------------------------------------------------------------- one attempt

def branch_cost(b, vc):
    return sum(1 if p[2] == q[2] else vc for p, q in zip(b, b[1:]))


def route_order(grid, order, search=search_dijkstra, pin_mode="file", dr3=True, stats=None):
    """Same structure as run.route_in_order, with a pluggable search and pin order.
    pin_mode: 'file', 'mst', or 'best' (all permutations, keep the cheapest tree).
    stats: list that receives one dict per branch (net, branch, labelled, cost)."""
    vc = grid["via_cost"]
    occupied, v12, v23, routes = set(), set(), set(), {}
    all_pins = {n["name"]: set(n["pins"]) for n in grid["nets"]}
    for net in order:
        other = set().union(*[s for k, s in all_pins.items() if k != net["name"]])
        if pin_mode == "best":
            candidates = itertools.permutations(net["pins"])
        elif pin_mode == "mst":
            candidates = [pins_mst(net["pins"])]
        else:
            candidates = [pins_file(net["pins"])]
        best = None
        for pins in candidates:
            pins = list(pins)
            tree, branches, local, ok = {pins[0]}, [], [], True
            for i in range(1, len(pins)):
                forb = set(pins[i + 1:]) | occupied | other
                b, lab = search(grid, tree, pins[i], forb, v12 if dr3 else set(), v23 if dr3 else set())
                if b is None:
                    ok = False
                    break
                local.append({"net": net["name"], "branch": i, "labelled": lab, "cost": branch_cost(b, vc)})
                branches.append(b)
                tree.update(b)
            if ok:
                c = sum(branch_cost(b, vc) for b in branches)
                if best is None or c < best[0]:
                    best = (c, branches, tree, local)
        if best is None:
            return None, net["name"]
        _, branches, tree, local = best
        if stats is not None:
            stats.extend(local)
        routes[net["name"]] = branches
        occupied |= tree
        for b in branches:
            for p, q in zip(b, b[1:]):
                if p[2] != q[2]:
                    (v23 if max(p[2], q[2]) == 3 else v12).add((p[0], p[1]))
    return routes, None


# ---------------------------------------------------------------- rip-up loop

def hpwl(net):
    xs = [p[0] for p in net["pins"]]
    ys = [p[1] for p in net["pins"]]
    return max(xs) - min(xs) + max(ys) - min(ys)


NET_ORDERS = {
    "file": lambda nets: list(nets),
    "shortest_first": lambda nets: sorted(nets, key=hpwl),
    "longest_first": lambda nets: sorted(nets, key=hpwl, reverse=True),
}


def route_ripup(grid, net_order="file", search=search_dijkstra, pin_mode="file", max_tries=99, stats=None):
    """Same rip-up rule as run.route_all (move the failed net to the front),
    starting from a chosen first order.  Returns a result dict."""
    order = NET_ORDERS[net_order](grid["nets"])
    t0 = time.perf_counter()
    for tries in range(max_tries):
        st = [] if stats is not None else None
        routes, failed = route_order(grid, order, search, pin_mode, True, st)
        if failed is None:
            if stats is not None:
                stats.extend(st)
            out = [{"name": n["name"], "branches": routes[n["name"]]} for n in grid["nets"]]
            return dict(ok=True, routes=out, ripups=tries, order=[n["name"] for n in order],
                        time=time.perf_counter() - t0, **measure(grid, out))
        j = next(k for k, n in enumerate(order) if n["name"] == failed)
        n = order.pop(j)
        order.insert(0, n) if j else order.append(n)
    return dict(ok=False, ripups=max_tries, time=time.perf_counter() - t0, wl=None, vias=None, cost=None)


def measure(grid, out):
    wl = sum(1 for r in out for b in r["branches"] for p, q in zip(b, b[1:]) if p[2] == q[2])
    vias = sum(1 for r in out for b in r["branches"] for p, q in zip(b, b[1:]) if p[2] != q[2])
    return dict(wl=wl, vias=vias, cost=wl + grid["via_cost"] * vias)


def check_legal(path, out):
    """Run the course grader's legality checker on a routing."""
    W, H, vc, blocks, nets = grade.o5_parse(path)
    total, msg = grade.o5_check(W, H, vc, blocks, nets, run.format_routes(out))
    return total, msg


def write_tsv(name, header, rows):
    p = os.path.join(RESULTS, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(str(v) for v in r) + "\n")
    return p
