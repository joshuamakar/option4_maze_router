"""Shared code for the alternatives study.

Everything here uses the submitted run.py (parse_input, is_legal_move,
dijkstra, traceback, format_routes), so the baseline is exactly the graded
router. This file adds:
  - a copy of the routing loop that counts labelled points per branch and
    lets us swap the search, the pin order and the first net order,
  - the A* search (the main alternative),
  - small helpers (cost, legality check with the course grader, TSV output).
run.py itself is not changed by anything in experiments/.
"""
import heapq
import itertools
import os
import sys
import time

# folders
EXPERIMENTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EXPERIMENTS_DIR)                  # the repository root
TESTS = os.path.join(ROOT, "tests", "maze", "visible")
RESULTS = os.path.join(EXPERIMENTS_DIR, "results")
os.makedirs(RESULTS, exist_ok=True)

# import the submitted router and the course grader from the repository root
sys.path.insert(0, ROOT)
import run      # noqa: E402
import grade    # noqa: E402

# the moves allowed on each layer: (dx, dy, new layer), same as in run.py
MOVES = {
    1: [(1, 0, 1), (-1, 0, 1), (0, 0, 2)],
    2: [(0, 1, 2), (0, -1, 2), (0, 0, 1), (0, 0, 3)],
    3: [(1, 0, 3), (-1, 0, 3), (0, 0, 2)],
}


# ---------------------------------------------------------------- searches
# Every search takes the same arguments and returns (branch, labelled):
#   branch   = list of points from the tree to the target, or None if unreachable
#   labelled = how many grid points got a label (a cost) during the search

def search_dijkstra(grid, tree, target, forbidden, v12, v23):
    """The submitted search: run.dijkstra, then run.traceback."""
    distance = run.dijkstra(grid, tree, forbidden, v12, v23)
    if target not in distance:
        return None, len(distance)
    branch = run.traceback(target, tree, grid, distance, v12, v23)
    return branch, len(distance)


def astar_h(p, target, via_cost):
    """A lower bound on the cost from point p to the target pin (which is on M1).

    Wire steps: at least |dx| + |dy|.
    Vias: at least (layer - 1) to get back down to M1. And if p is on M1 but
    still has to change y, it must go up to M2 and come back: 2 vias.
    The real cost can never be smaller, so A* still finds the cheapest path."""
    x, y, layer = p
    tx, ty, tl = target
    dx = abs(x - tx)
    dy = abs(y - ty)
    vias = layer - 1
    if layer == 1 and dy != 0:
        vias = 2
    return dx + dy + via_cost * vias


def search_astar(grid, tree, target, forbidden, v12, v23, lee_traceback=False):
    """A* from every tree point toward one target pin.

    Same moves, costs and rules as run.py (it uses run.is_legal_move). The
    queue is ordered by cost + astar_h, and the search stops as soon as the
    target is taken off the queue.

    lee_traceback=False: rebuild the path by following parent pointers.
    lee_traceback=True:  run the submitted traceback (N, E, S, W, Up, Down)
                         on the exact labels, so the branch is the same as run.py's."""
    via_cost = grid["via_cost"]
    g = {}          # best known cost from the tree to each point (its label)
    parent = {}     # the point we came from
    queue = []      # heap of (cost + estimate, cost, point)
    for p in tree:
        g[p] = 0
        parent[p] = None
        heapq.heappush(queue, (astar_h(p, target, via_cost), 0, p))

    closed = set()  # points whose label is final
    while len(queue) > 0:
        f, cost, p = heapq.heappop(queue)
        if p in closed or cost > g[p]:
            continue            # an old, out-of-date queue entry
        closed.add(p)

        if p == target and lee_traceback:
            # labels of closed points are exact, so run.traceback can use them
            exact = {}
            for q in closed:
                exact[q] = g[q]
            try:
                return run.traceback(target, tree, grid, exact, v12, v23), len(g)
            except RuntimeError:
                pass  # a point the traceback needs was never closed: use parents below

        if p == target:
            path = []
            while p is not None:
                path.append(p)
                p = parent[p]
            path.reverse()
            return path, len(g)

        x, y, layer = p
        for dx, dy, new_layer in MOVES[layer]:
            q = (x + dx, y + dy, new_layer)
            if not run.is_legal_move(grid, x, q[0], y, q[1], layer, new_layer, forbidden, v12, v23):
                continue
            if new_layer != layer:
                new_cost = cost + via_cost
            else:
                new_cost = cost + 1
            if q not in g or new_cost < g[q]:
                g[q] = new_cost
                parent[q] = p
                heapq.heappush(queue, (new_cost + astar_h(q, target, via_cost), new_cost, q))
    return None, len(g)


def search_astar_lee(grid, tree, target, forbidden, v12, v23):
    """A* labels + the submitted Lee traceback rule."""
    return search_astar(grid, tree, target, forbidden, v12, v23, lee_traceback=True)


# ---------------------------------------------------------------- pin orders

def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def pins_mst(pins):
    """Minimum-spanning-tree (Prim's) order from the first pin: the next pin to
    join is always the one closest to any pin already joined."""
    done = [pins[0]]
    left = list(pins[1:])
    while len(left) > 0:
        best = None
        best_dist = None
        for q in left:
            # distance from q to the nearest pin already joined
            d = None
            for p in done:
                if d is None or manhattan(q, p) < d:
                    d = manhattan(q, p)
            if best is None or d < best_dist:
                best = q
                best_dist = d
        left.remove(best)
        done.append(best)
    return done


def pin_orders_to_try(pins, pin_mode):
    """'file': the file order. 'mst': Prim's order. 'best': every order."""
    if pin_mode == "best":
        return list(itertools.permutations(pins))
    if pin_mode == "mst":
        return [pins_mst(pins)]
    return [list(pins)]


# ---------------------------------------------------------------- one routing attempt

def branch_cost(branch, via_cost):
    cost = 0
    for k in range(len(branch) - 1):
        if branch[k][2] == branch[k + 1][2]:
            cost += 1               # wire step
        else:
            cost += via_cost        # via
    return cost


def add_vias(branches, v12, v23):
    """Record the (x, y) of every via in these branches, by cut (1-2 or 2-3)."""
    for branch in branches:
        for k in range(len(branch) - 1):
            p = branch[k]
            q = branch[k + 1]
            if p[2] != q[2]:
                if max(p[2], q[2]) == 3:
                    v23.add((p[0], p[1]))
                else:
                    v12.add((p[0], p[1]))


def pins_of_other_nets(grid, net_name):
    other = set()
    for net in grid["nets"]:
        if net["name"] != net_name:
            for p in net["pins"]:
                other.add(p)
    return other


def route_order(grid, order, search=search_dijkstra, pin_mode="file", dr3=True, stats=None):
    """Same as run.route_in_order, but with a choice of search and pin order.

    Returns (routes, None) when every net routes, or (None, name) of the first
    net that fails. If stats is a list, one dict per branch is added to it:
    {"net", "branch", "labelled", "cost"}. dr3=False turns the via-spacing
    check off (used only to measure what DR3 costs)."""
    via_cost = grid["via_cost"]
    occupied = set()
    v12 = set()
    v23 = set()
    routes = {}

    for net in order:
        other = pins_of_other_nets(grid, net["name"])
        if dr3:
            check12, check23 = v12, v23
        else:
            check12, check23 = set(), set()

        # try each pin order allowed by pin_mode and keep the cheapest tree
        best = None     # (cost, branches, tree, branch stats)
        for pins in pin_orders_to_try(net["pins"], pin_mode):
            pins = list(pins)
            tree = {pins[0]}
            branches = []
            local_stats = []
            ok = True
            for i in range(1, len(pins)):
                forbidden = set(pins[i + 1:]) | occupied | other
                branch, labelled = search(grid, tree, pins[i], forbidden, check12, check23)
                if branch is None:
                    ok = False
                    break
                local_stats.append({"net": net["name"], "branch": i, "labelled": labelled,
                                    "cost": branch_cost(branch, via_cost)})
                branches.append(branch)
                tree.update(branch)
            if ok:
                cost = 0
                for branch in branches:
                    cost += branch_cost(branch, via_cost)
                if best is None or cost < best[0]:
                    best = (cost, branches, tree, local_stats)

        if best is None:
            return None, net["name"]
        cost, branches, tree, local_stats = best
        if stats is not None:
            stats.extend(local_stats)
        routes[net["name"]] = branches
        occupied |= tree
        add_vias(branches, v12, v23)

    return routes, None


# ---------------------------------------------------------------- rip-up loop

def hpwl(net):
    """Half-perimeter of the box around the net's pins (a length estimate)."""
    xs = []
    ys = []
    for p in net["pins"]:
        xs.append(p[0])
        ys.append(p[1])
    return max(xs) - min(xs) + max(ys) - min(ys)


NET_ORDERS = ["file", "shortest_first", "longest_first"]


def first_order(nets, net_order):
    """The net order to start the rip-up loop from."""
    if net_order == "shortest_first":
        return sorted(nets, key=hpwl)
    if net_order == "longest_first":
        return sorted(nets, key=hpwl, reverse=True)
    return list(nets)


def route_ripup(grid, net_order="file", search=search_dijkstra, pin_mode="file", max_tries=99, stats=None):
    """The same rip-up rule as run.route_all (move the net that failed to the
    front, or to the back if it was already first), starting from a chosen
    first order. Returns a dict with ok, routes, ripups, order, time, wl, vias, cost."""
    order = first_order(grid["nets"], net_order)
    start = time.perf_counter()
    for tries in range(max_tries):
        if stats is not None:
            attempt_stats = []
        else:
            attempt_stats = None
        routes, failed = route_order(grid, order, search, pin_mode, True, attempt_stats)

        if failed is None:
            if stats is not None:
                stats.extend(attempt_stats)     # keep only the attempt that worked
            out = []
            for net in grid["nets"]:            # print order = file order
                out.append({"name": net["name"], "branches": routes[net["name"]]})
            names = []
            for net in order:
                names.append(net["name"])
            result = {"ok": True, "routes": out, "ripups": tries, "order": names,
                      "time": time.perf_counter() - start}
            result.update(measure(grid, out))
            return result

        # find the failed net and move it
        for j in range(len(order)):
            if order[j]["name"] == failed:
                net = order.pop(j)
                if j != 0:
                    order.insert(0, net)
                else:
                    order.append(net)
                break

    return {"ok": False, "ripups": max_tries, "time": time.perf_counter() - start,
            "wl": None, "vias": None, "cost": None}


def measure(grid, out):
    """Total WL, vias and cost of a routing in the run.py format."""
    wl = 0
    vias = 0
    for route in out:
        for branch in route["branches"]:
            for k in range(len(branch) - 1):
                if branch[k][2] == branch[k + 1][2]:
                    wl += 1
                else:
                    vias += 1
    return {"wl": wl, "vias": vias, "cost": wl + grid["via_cost"] * vias}


def check_legal(path, out):
    """Check a routing with the course grader's own DR1-DR3 checker.
    Returns (total cost or None, error message)."""
    W, H, via_cost, blocks, nets = grade.o5_parse(path)
    return grade.o5_check(W, H, via_cost, blocks, nets, run.format_routes(out))


def write_tsv(name, header, rows):
    """Write a tab-separated table to experiments/results/<name>."""
    path = os.path.join(RESULTS, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(header) + "\n")
        for row in rows:
            values = []
            for v in row:
                values.append(str(v))
            f.write("\t".join(values) + "\n")
    return path
