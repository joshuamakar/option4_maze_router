"""Run every experiment of the alternatives study and the report items.

    python3 experiments/run_all.py

Writes tab-separated tables, SVGs and PNG plots to experiments/results/.
Needs matplotlib for the plots (pip install matplotlib); the tables do not.

Steps, in order:
  machine  which computer the timings come from
  E0       check that this harness gives exactly run.py's output
  R1-R4    the four report items of the handout (bus.txt)
  ALT      the alternatives on the public cases
  TIE      all 720 net orders of multi.txt
  SCALE    random grids of growing size
  plots
"""
import io
import itertools
import os
import platform
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (RESULTS, TESTS, NET_ORDERS, run, route_ripup, route_order, measure,
                    search_dijkstra, search_astar, search_astar_lee, check_legal,
                    write_tsv, branch_cost, add_vias, pins_of_other_nets)
from gen_grids import generate
import draw     # the repository's draw.py (common.py put the repository root on the path)

CASES = ["multi", "bus"]


# ------------------------------------------------------------------ helpers

def route_with_report(grid):
    """Call the submitted run.route_all. It prints its rip-up report to
    stderr, so stderr is caught in a string while it runs.
    Returns (routes, rip_ups, successful_order)."""
    saved = sys.stderr
    sys.stderr = io.StringIO()
    try:
        out = run.route_all(grid)
        report = sys.stderr.getvalue()
    finally:
        sys.stderr = saved

    # the report has two lines:
    #   Number of rip ups: 1
    #   Successful order: N7 N1 N2 ...
    rip_ups = ""
    order = ""
    for line in report.splitlines():
        if line.startswith("Number of rip ups:"):
            rip_ups = line.split(":", 1)[1].strip()
        elif line.startswith("Successful order:"):
            order = line.split(":", 1)[1].strip()
    return out, rip_ups, order


def load(case, via_cost=None):
    """Read a public test case, optionally with another VIA_COST."""
    grid = run.parse_input(os.path.join(TESTS, case + ".txt"))
    if via_cost is not None:
        grid["via_cost"] = via_cost
    return grid


def find_net(grid, name):
    for net in grid["nets"]:
        if net["name"] == name:
            return net
    return None


# ------------------------------------------------------------------ machine

def machine():
    """Write which computer and Python the timings come from."""
    cpu = platform.processor()
    if cpu == "":
        cpu = platform.machine()
    try:
        with open("/proc/cpuinfo") as f:          # Linux only
            for line in f:
                if line.startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    info = [platform.platform(), cpu, f"{os.cpu_count()} logical CPUs",
            "Python " + platform.python_version()]
    with open(os.path.join(RESULTS, "machine.txt"), "w") as f:
        f.write("\n".join(info) + "\n")
    print("machine:", " | ".join(info))


# ------------------------------------------------------------------ E0: the harness equals run.py

def e0_baseline():
    print("E0  experiments baseline reproduces run.py exactly")
    for case in CASES:
        submitted, rip_ups, order = route_with_report(load(case))
        harness = route_ripup(load(case))
        same = run.format_routes(submitted) == run.format_routes(harness["routes"])
        print(f"    {case}: identical output = {same}")
        if not same:
            raise SystemExit("baseline drifted from run.py")


# ------------------------------------------------------------------ R1: report item 1

def r1_report():
    print("R1  total cost, WL, vias, order, rip-ups (submitted run.py)")
    rows = []
    for case in CASES:
        times = []
        for _ in range(5):      # one timing is noisy: use the median of 5 runs
            grid = load(case)
            start = time.perf_counter()
            out, rip_ups, order = route_with_report(grid)
            times.append(time.perf_counter() - start)
        median = statistics.median(times)
        m = measure(grid, out)
        row = [case, m["cost"], m["wl"], m["vias"], rip_ups, order, f"{median * 1000:.1f}"]
        rows.append(row)
        print(f"    {row}")
    write_tsv("r1_summary.tsv", ["case", "cost", "WL", "vias", "rip_ups", "successful_order",
                                 "median_time_ms_of_5"], rows)


# ------------------------------------------------------------------ R2: VIA_COST sweep

def r2_via_sweep():
    print("R2  bus.txt with VIA_COST 1, 2, 5 (submitted run.py)")
    rows = []
    for via_cost in (1, 2, 5):
        grid = load("bus", via_cost)
        out, rip_ups, order = route_with_report(grid)
        m = measure(grid, out)
        row = [via_cost, m["wl"], m["vias"], m["cost"], rip_ups]
        rows.append(row)
        print(f"    {row}")
    write_tsv("r2_via_sweep.tsv", ["via_cost", "WL", "vias", "total_cost", "rip_ups"], rows)
    return rows


# ------------------------------------------------------------------ R3: where DR3 forced a detour

def vias_near_path(path, v12, v23):
    """Routed vias that are within 1 (diagonals too) of some point of the path."""
    near = set()
    for (x, y) in v12 | v23:
        for p in path:
            if abs(p[0] - x) <= 1 and abs(p[1] - y) <= 1:
                near.add((x, y))
    return sorted(near)


def r3_dr3():
    """Replay bus.txt in the order that worked. For every branch, search once
    with the DR3 check and once without it, from the same state. If the branch
    is cheaper without DR3, DR3 forced a detour there."""
    print("R3  branches where DR3 changed the route on bus.txt")
    grid = load("bus")
    base = route_ripup(grid)

    # the final routing, net by net
    final_branches = {}
    for route in base["routes"]:
        final_branches[route["name"]] = route["branches"]

    occupied = set()
    v12 = set()
    v23 = set()
    rows = []
    detours = []        # (net name, path without DR3) for the pictures
    for name in base["order"]:
        net = find_net(grid, name)
        other = pins_of_other_nets(grid, name)
        pins = net["pins"]
        tree = {pins[0]}
        for i in range(1, len(pins)):
            forbidden = set(pins[i + 1:]) | occupied | other
            with_dr3, _ = search_dijkstra(grid, tree, pins[i], forbidden, v12, v23)
            without, _ = search_dijkstra(grid, tree, pins[i], forbidden, set(), set())
            cost_with = branch_cost(with_dr3, grid["via_cost"])
            cost_without = branch_cost(without, grid["via_cost"])
            if cost_with != cost_without or with_dr3 != without:
                if cost_with > cost_without:
                    kind = "detour"
                    detours.append((name, without))
                else:
                    kind = "same cost, different via position/path"
                blockers = vias_near_path(without, v12, v23)
                rows.append([name, i, cost_without, cost_with, cost_with - cost_without, kind, blockers])
                print(f"    net {name} branch {i}: cost {cost_without} without DR3, "
                      f"{cost_with} with DR3 (+{cost_with - cost_without})")
            tree.update(with_dr3)
        occupied |= tree
        add_vias(final_branches[name], v12, v23)

    if len(rows) == 0:
        print("    (no branch changed; DR3 only shaped the order)")
    write_tsv("r3_dr3_detours.tsv", ["net", "branch", "cost_without_DR3", "cost_with_DR3", "added",
                                     "kind", "nearby_vias_xy"], rows)

    # pictures: the legal routing, then one picture per detour with the DR3-free path dashed
    routes_path = os.path.join(RESULTS, "bus.routes")
    with open(routes_path, "w", encoding="utf-8") as f:
        f.write(run.format_routes(base["routes"]))
    svg = draw.draw_svg(os.path.join(TESTS, "bus.txt"), routes_path)
    with open(os.path.join(RESULTS, "bus.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    for name, path in detours:
        with open(os.path.join(RESULTS, f"bus_dr3_{name}.svg"), "w", encoding="utf-8") as f:
            f.write(add_dashed_path(svg, grid, name, path))
    return rows


def add_dashed_path(svg, grid, name, path):
    """Return the SVG with `path` drawn on top as a dashed black line, a note
    under the panels, and 30 more pixels of height to fit the note.
    Uses the same pixel layout as draw.py."""
    H = grid["height"]
    panel_w = grid["width"] * draw.CELL
    extra = []
    for k in range(len(path) - 1):
        p = path[k]
        q = path[k + 1]
        for panel_index in range(3):
            layer = panel_index + 1
            left = panel_index * (panel_w + 2 * draw.PAD + draw.GAP)
            px = left + draw.PAD + p[0] * draw.CELL + draw.CELL / 2
            py = 40 + draw.PAD + (H - 1 - p[1]) * draw.CELL + draw.CELL / 2
            qx = left + draw.PAD + q[0] * draw.CELL + draw.CELL / 2
            qy = 40 + draw.PAD + (H - 1 - q[1]) * draw.CELL + draw.CELL / 2
            if p[2] == layer and q[2] == layer:
                extra.append(f'<line x1="{px}" y1="{py}" x2="{qx}" y2="{qy}" '
                             f'stroke="black" stroke-width="2" stroke-dasharray="4,3"/>')
            elif p[2] != q[2] and (p[2] == layer or q[2] == layer):
                extra.append(f'<circle cx="{px}" cy="{py}" r="9" fill="none" '
                             f'stroke="black" stroke-width="2" stroke-dasharray="3,2"/>')
    note = (f'<text x="{draw.PAD}" y="{40 + 2 * draw.PAD + H * draw.CELL + 40}" font-size="13">'
            f'dashed black: route the branch would take if DR3 were ignored ({name})</text>')
    svg = svg.replace("</svg>", "\n".join(extra) + "\n" + note + "\n</svg>")

    # make the picture 30 pixels taller: change the height in viewBox="0 0 W H"
    start = svg.index('viewBox="0 0 ') + len('viewBox="0 0 ')
    end = svg.index('"', start)
    width, height = svg[start:end].split()
    return svg[:start] + f"{width} {int(height) + 30}" + svg[end:]


# ------------------------------------------------------------------ R4: labelled points per branch

def r4_labelled():
    print("R4  grid points labelled per branch on bus.txt: Dijkstra (run.py) vs A* (same Lee traceback, identical routes)")
    stats_d = []
    stats_a = []
    d = route_ripup(load("bus"), search=search_dijkstra, stats=stats_d)
    a = route_ripup(load("bus"), search=search_astar_lee, stats=stats_a)
    if run.format_routes(a["routes"]) != run.format_routes(d["routes"]):
        raise SystemExit("A* + Lee traceback should give identical routes")

    # same nets, same order, same branches, so the two lists line up one to one
    rows = []
    total_d = 0
    total_a = 0
    for k in range(len(stats_d)):
        x = stats_d[k]
        y = stats_a[k]
        saving = 100 * (1 - y["labelled"] / x["labelled"])
        rows.append([x["net"], x["branch"], x["labelled"], y["labelled"], f"{saving:.0f}%", x["cost"], y["cost"]])
        total_d += x["labelled"]
        total_a += y["labelled"]
    print(f"    {len(rows)} branches; Dijkstra labels {total_d} points, A* {total_a} "
          f"({100 * (1 - total_a / total_d):.0f}% fewer); total cost {d['cost']} vs {a['cost']}")
    write_tsv("r4_labelled_per_branch.tsv", ["net", "branch", "dijkstra_labelled", "astar_labelled",
                                             "saving", "dijkstra_cost", "astar_cost"], rows)
    return rows


# ------------------------------------------------------------------ ALT: alternatives on the public cases

SEARCHES = [("dijkstra", search_dijkstra),
            ("astar_lee_traceback", search_astar_lee),
            ("astar_parent_path", search_astar)]


def alternatives():
    print("ALT alternatives on the public cases")
    rows = []
    for case in CASES:
        for search_name, search in SEARCHES:
            for net_order in NET_ORDERS:
                for pin_order in ("file", "mst", "best"):
                    stats = []
                    r = route_ripup(load(case), net_order, search, pin_order, stats=stats)
                    if r["ok"]:
                        total, message = check_legal(os.path.join(TESTS, case + ".txt"), r["routes"])
                        if message == "":
                            legal = "legal"
                        else:
                            legal = message
                    else:
                        legal = "failed"
                    labelled = 0
                    for s in stats:
                        labelled += s["labelled"]
                    rows.append([case, search_name, net_order, pin_order, r["cost"], r["wl"], r["vias"],
                                 r["ripups"], labelled, f"{r['time'] * 1000:.1f}", legal])
    for row in rows:
        values = []
        for v in row:
            values.append(str(v))
        print("    " + "\t".join(values))
    write_tsv("alt_public_cases.tsv", ["case", "search", "net_order", "pin_order", "cost", "WL", "vias",
                                       "rip_ups", "labelled_points", "time_ms", "legal"], rows)
    return rows


# ------------------------------------------------------------------ TIE: every net order of multi.txt

def tiebreak_study():
    """Try all 720 orders of the 6 nets in multi.txt (no rip-up), once with
    run.py's search and once with A* that rebuilds paths from parent pointers."""
    print("TIE every net order of multi.txt: how many route all nets?")
    grid = load("multi")
    rows = []
    for name, search in [("dijkstra (run.py)", search_dijkstra), ("astar_parent_path", search_astar)]:
        ok = 0
        for order in itertools.permutations(grid["nets"]):
            routes, failed = route_order(grid, list(order), search)
            if failed is None:
                ok += 1
        rows.append([name, ok, 720])
        print(f"    {name}: {ok} of 720 orders route every net")
    write_tsv("tiebreak_multi_all_orders.tsv", ["search", "orders_that_route", "orders_tried"], rows)


# ------------------------------------------------------------------ SCALE: growth with grid size

# (name, search, first net order, pin order).
# The first two give identical routes, so they compare effort (points, time).
# The others change the order, so they compare quality (cost).
SCALE_VARIANTS = [("dijkstra", search_dijkstra, "file", "file"),
                  ("astar", search_astar_lee, "file", "file"),
                  ("astar+shortest_first", search_astar_lee, "shortest_first", "file"),
                  ("astar+mst_pins", search_astar_lee, "file", "mst"),
                  ("astar+shortest_first+best_pins", search_astar_lee, "shortest_first", "best")]


def scaling(sizes=(10, 16, 24, 32, 48, 64), seeds=(1, 2, 3)):
    print("SCALE random grids: effort (Dijkstra vs A*) and quality (net and pin orders) as size grows")
    tmp = os.path.join(RESULTS, "_grid.txt")
    rows = []
    for size in sizes:
        nets = max(3, size // 3)
        for seed in seeds:
            with open(tmp, "w") as f:
                f.write(generate(size, nets, seed))
            line = []
            for name, search, net_order, pin_order in SCALE_VARIANTS:
                grid = run.parse_input(tmp)
                stats = []
                r = route_ripup(grid, net_order, search, pin_order, max_tries=30, stats=stats)
                labelled = 0
                for s in stats:
                    labelled += s["labelled"]
                rows.append([size, nets, seed, name, r["ok"], r["cost"], r["ripups"], labelled,
                             f"{r['time'] * 1000:.1f}"])
                line.append(f"{name} cost={r['cost']} t={r['time'] * 1000:.1f}ms")
            print(f"    size {size} seed {seed}: " + " | ".join(line))
    os.remove(tmp)
    write_tsv("scaling.tsv", ["size", "nets", "seed", "search", "routed", "cost", "rip_ups",
                              "labelled_points", "time_ms"], rows)
    return rows


# ------------------------------------------------------------------ plots

def mean_over_seeds(scale, size, name, column):
    """Mean of one column of the scaling rows for one grid size and one variant."""
    values = []
    for r in scale:
        if r[0] == size and r[3] == name:
            values.append(float(r[column]))
    return statistics.mean(values)


def plots(sweep, labelled, scale):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: tables written, plots skipped")
        return

    # R2: WL and vias for each VIA_COST
    fig, ax = plt.subplots(figsize=(6, 3.6))
    wl = []
    vias = []
    names = []
    for r in sweep:
        names.append(f"VIA_COST {r[0]}")
        wl.append(r[1])
        vias.append(r[2])
    ax.bar([-0.2, 0.8, 1.8], wl, 0.4, label="WL (wire steps)")
    ax.bar([0.2, 1.2, 2.2], vias, 0.4, label="vias")
    ax.set_xticks([0, 1, 2], names)
    ax.set_ylabel("count")
    ax.set_title("bus.txt: WL vs vias as via cost rises")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "r2_via_sweep.png"), dpi=160)

    # R4: labelled points per branch
    fig, ax = plt.subplots(figsize=(8, 3.6))
    names = []
    dijkstra = []
    astar = []
    for r in labelled:
        names.append(f"{r[0]}.{r[1]}")
        dijkstra.append(r[2])
        astar.append(r[3])
    positions = list(range(len(names)))
    ax.bar([i - 0.2 for i in positions], dijkstra, 0.4, label="Dijkstra (run.py)")
    ax.bar([i + 0.2 for i in positions], astar, 0.4, label="A*")
    ax.set_xticks(positions, names, rotation=60)
    ax.set_xlabel("net.branch")
    ax.set_ylabel("grid points labelled")
    ax.set_title("bus.txt: points labelled per branch")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "r4_labelled.png"), dpi=160)

    sizes = sorted(set(r[0] for r in scale))

    # SCALE: effort of Dijkstra vs A*
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.8))
    for name in ("dijkstra", "astar"):
        points = []
        times = []
        for size in sizes:
            points.append(mean_over_seeds(scale, size, name, 7))
            times.append(mean_over_seeds(scale, size, name, 8))
        left.plot(sizes, points, "o-", label=name)
        right.plot(sizes, times, "o-", label=name)
    left.set_xlabel("grid size N (N x N, N/3 nets)")
    left.set_ylabel("points labelled (all branches)")
    left.set_yscale("log")
    right.set_xlabel("grid size N (N x N, N/3 nets)")
    right.set_ylabel("routing time (ms)")
    right.set_yscale("log")
    for ax in (left, right):
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Random grids (gen_grids.py): Dijkstra vs A*, mean of 3 seeds")
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "scaling.png"), dpi=160)

    # SCALE: cost of each ordering alternative, relative to file order (all with A*)
    base_cost = {}
    for r in scale:
        if r[3] == "astar":
            base_cost[(r[0], r[2])] = r[5]
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.8))
    for variant in SCALE_VARIANTS[1:]:
        name = variant[0]
        relative = []
        times = []
        for size in sizes:
            changes = []
            for r in scale:
                if r[0] == size and r[3] == name and r[4]:
                    base = base_cost[(r[0], r[2])]
                    if base:
                        changes.append(100.0 * (r[5] - base) / base)
            relative.append(statistics.mean(changes))
            times.append(mean_over_seeds(scale, size, name, 8))
        if name == "astar":
            label = "file order (run.py)"
        else:
            label = name.replace("astar+", "")
        left.plot(sizes, relative, "o-", label=label)
        right.plot(sizes, times, "o-", label=label)
    left.axhline(0, color="#888", lw=0.8)
    left.set_xlabel("grid size N (N x N, N/3 nets)")
    left.set_ylabel("total cost vs file order (%)")
    right.set_xlabel("grid size N (N x N, N/3 nets)")
    right.set_ylabel("routing time (ms)")
    right.set_yscale("log")
    for ax in (left, right):
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
    fig.suptitle("Random grids (gen_grids.py): net and pin order, A* search, mean of 3 seeds")
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "scaling_cost.png"), dpi=160)
    print("plots written")


# ------------------------------------------------------------------ main

if __name__ == "__main__":
    machine()
    e0_baseline()
    r1_report()
    sweep = r2_via_sweep()
    r3_dr3()
    labelled = r4_labelled()
    alternatives()
    tiebreak_study()
    scale = scaling()
    plots(sweep, labelled, scale)
    print(f"\nall results in {RESULTS}")
