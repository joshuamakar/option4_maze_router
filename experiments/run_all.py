"""Run every experiment of the alternatives study and the report items.

    python3 experiments/run_all.py

Writes tab-separated tables, SVGs and PNG plots to experiments/results/.
Needs matplotlib for the plots (pip install matplotlib); the tables do not.
"""
import contextlib
import io
import os
import re
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (RESULTS, TESTS, NET_ORDERS, run, route_ripup, route_order, measure,
                    search_dijkstra, search_astar, search_astar_lee, route_order, check_legal, write_tsv, branch_cost)
from gen_grids import generate
import draw

CASES = ["multi", "bus"]


def quiet(fn, *a):
    """Call the submitted router with its stderr report captured."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        out = fn(*a)
    return out, err.getvalue()


def load(case, via_cost=None):
    g = run.parse_input(os.path.join(TESTS, case + ".txt"))
    if via_cost is not None:
        g["via_cost"] = via_cost
    return g


# ------------------------------------------------------------------ E0: baseline equals run.py

def e0_baseline():
    print("E0  experiments baseline reproduces run.py exactly")
    for c in CASES:
        g = load(c)
        mine, _ = quiet(run.route_all, g)
        base = route_ripup(load(c))
        same = run.format_routes(mine) == run.format_routes(base["routes"])
        print(f"    {c}: identical output = {same}")
        assert same, "baseline drifted from run.py"


# ------------------------------------------------------------------ R1: report item 1

def r1_report():
    print("R1  total cost, WL, vias, order, rip-ups (submitted run.py)")
    rows = []
    for c in CASES:
        g = load(c)
        t0 = time.perf_counter()
        out, err = quiet(run.route_all, g)
        dt = time.perf_counter() - t0
        m = measure(g, out)
        rip = re.search(r"rip ups: (\d+)", err).group(1)
        order = re.search(r"Successful order: (.*)", err).group(1)
        rows.append([c, m["cost"], m["wl"], m["vias"], rip, order, f"{dt * 1000:.1f}"])
        print(f"    {rows[-1]}")
    write_tsv("r1_summary.tsv", ["case", "cost", "WL", "vias", "rip_ups", "successful_order", "time_ms"], rows)


# ------------------------------------------------------------------ R2: VIA_COST sweep

def r2_via_sweep():
    print("R2  bus.txt with VIA_COST 1, 2, 5 (submitted run.py)")
    rows = []
    for vc in (1, 2, 5):
        g = load("bus", vc)
        out, err = quiet(run.route_all, g)
        m = measure(g, out)
        rip = re.search(r"rip ups: (\d+)", err).group(1)
        rows.append([vc, m["wl"], m["vias"], m["cost"], rip])
        print(f"    {rows[-1]}")
    write_tsv("r2_via_sweep.tsv", ["via_cost", "WL", "vias", "total_cost", "rip_ups"], rows)
    return rows


# ------------------------------------------------------------------ R3: where DR3 forced a detour

def r3_dr3():
    """Replay bus.txt in the order that succeeded.  For every branch, search
    once with the DR3 via-spacing check and once without it, from the same
    state.  A cheaper result without DR3 means DR3 forced a detour there."""
    print("R3  branches where DR3 changed the route on bus.txt")
    g = load("bus")
    base = route_ripup(g)
    order = [next(n for n in g["nets"] if n["name"] == k) for k in base["order"]]
    occupied, v12, v23, rows, alt = set(), set(), set(), [], []
    all_pins = {n["name"]: set(n["pins"]) for n in g["nets"]}
    for net in order:
        other = set().union(*[s for k, s in all_pins.items() if k != net["name"]])
        pins, tree = net["pins"], {net["pins"][0]}
        for i in range(1, len(pins)):
            forb = set(pins[i + 1:]) | occupied | other
            with_dr3, _ = search_dijkstra(g, tree, pins[i], forb, v12, v23)
            free, _ = search_dijkstra(g, tree, pins[i], forb, set(), set())
            c1, c0 = branch_cost(with_dr3, g["via_cost"]), branch_cost(free, g["via_cost"])
            if c1 != c0 or with_dr3 != free:
                blockers = sorted({(x, y) for (x, y) in v12 | v23
                                   for p in free if abs(p[0] - x) <= 1 and abs(p[1] - y) <= 1})
                kind = "detour" if c1 > c0 else "same cost, different via position/path"
                rows.append([net["name"], i, c0, c1, c1 - c0, kind, blockers])
                if c1 > c0:
                    alt.append((net["name"], free))
                print(f"    net {net['name']} branch {i}: cost {c0} without DR3, {c1} with DR3 (+{c1 - c0})")
            tree.update(with_dr3)
        occupied |= tree
        for b in [r["branches"] for r in base["routes"] if r["name"] == net["name"]][0]:
            for p, q in zip(b, b[1:]):
                if p[2] != q[2]:
                    (v23 if max(p[2], q[2]) == 3 else v12).add((p[0], p[1]))
    if not rows:
        print("    (no branch changed; DR3 only shaped the order)")
    write_tsv("r3_dr3_detours.tsv", ["net", "branch", "cost_without_DR3", "cost_with_DR3", "added", "kind", "nearby_vias_xy"], rows)
    # picture: the legal routing, with the DR3-free paths dashed on top
    routes_path = os.path.join(RESULTS, "bus.routes")
    with open(routes_path, "w", encoding="utf-8") as f:
        f.write(run.format_routes(base["routes"]))
    svg = draw.draw_svg(os.path.join(TESTS, "bus.txt"), routes_path)
    with open(os.path.join(RESULTS, "bus.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    for name, path in alt:  # one picture per detour, easier to read on a slide
        with open(os.path.join(RESULTS, f"bus_dr3_{name}.svg"), "w", encoding="utf-8") as f:
            f.write(overlay(svg, g, [(name, path)]))
    return rows


def overlay(svg, g, alt):
    """Add the path each branch would take without DR3 as a dashed black line."""
    W, H = g["width"], g["height"]
    pw = W * draw.CELL
    extra = []
    for name, path in alt:
        for p, q in zip(path, path[1:]):
            for li, l in enumerate((1, 2, 3)):
                ox = li * (pw + 2 * draw.PAD + draw.GAP)
                X = lambda x: ox + draw.PAD + x * draw.CELL + draw.CELL / 2
                Y = lambda y: 40 + draw.PAD + (H - 1 - y) * draw.CELL + draw.CELL / 2
                if p[2] == q[2] == l:
                    extra.append(f'<line x1="{X(p[0])}" y1="{Y(p[1])}" x2="{X(q[0])}" y2="{Y(q[1])}" '
                                 f'stroke="black" stroke-width="2" stroke-dasharray="4,3"/>')
                elif p[2] != q[2] and l in (p[2], q[2]):
                    extra.append(f'<circle cx="{X(p[0])}" cy="{Y(p[1])}" r="9" fill="none" '
                                 f'stroke="black" stroke-width="2" stroke-dasharray="3,2"/>')
    note = (f'<text x="{draw.PAD}" y="{40 + 2 * draw.PAD + H * draw.CELL + 40}" font-size="13">'
            f'dashed black: route the branch would take if DR3 were ignored '
            f'({", ".join(n for n, _ in alt)})</text>')
    svg = svg.replace("</svg>", "\n".join(extra) + "\n" + note + "\n</svg>")
    # make room for the note
    return re.sub(r'viewBox="0 0 (\d+) (\d+)"', lambda m: f'viewBox="0 0 {m.group(1)} {int(m.group(2)) + 30}"', svg, count=1)


# ------------------------------------------------------------------ R4: labelled points per branch

def r4_labelled():
    print("R4  grid points labelled per branch on bus.txt: Dijkstra (run.py) vs A* (same Lee traceback, identical routes)")
    rows = []
    sd, sa = [], []
    d = route_ripup(load("bus"), search=search_dijkstra, stats=sd)
    a = route_ripup(load("bus"), search=search_astar_lee, stats=sa)
    assert run.format_routes(a["routes"]) == run.format_routes(d["routes"]), "A*+Lee should give identical routes"
    # same order and pin order, so the branches line up one to one
    for x, y in zip(sd, sa):
        rows.append([x["net"], x["branch"], x["labelled"], y["labelled"],
                     f"{100 * (1 - y['labelled'] / x['labelled']):.0f}%", x["cost"], y["cost"]])
    tot_d, tot_a = sum(r[2] for r in rows), sum(r[3] for r in rows)
    print(f"    {len(rows)} branches; Dijkstra labels {tot_d} points, A* {tot_a} "
          f"({100 * (1 - tot_a / tot_d):.0f}% fewer); total cost {d['cost']} vs {a['cost']}")
    write_tsv("r4_labelled_per_branch.tsv",
              ["net", "branch", "dijkstra_labelled", "astar_labelled", "saving", "dijkstra_cost", "astar_cost"], rows)
    return rows, d, a


# ------------------------------------------------------------------ A1/A2: alternatives on public cases

def alternatives():
    print("ALT alternatives on the public cases")
    rows = []
    for c in CASES:
        for search_name, search in (("dijkstra", search_dijkstra), ("astar_lee_traceback", search_astar_lee),
                                    ("astar_parent_path", search_astar)):
            for no in NET_ORDERS:
                for pm in ("file", "mst", "best"):
                    g = load(c)
                    st = []
                    r = route_ripup(g, no, search, pm, stats=st)
                    legal = check_legal(os.path.join(TESTS, c + ".txt"), r["routes"])[1] or "legal" if r["ok"] else "failed"
                    rows.append([c, search_name, no, pm, r["cost"], r["wl"], r["vias"], r["ripups"],
                                 sum(s["labelled"] for s in st), f"{r['time'] * 1000:.1f}", legal])
    for r in rows:
        print("    " + "\t".join(map(str, r)))
    write_tsv("alt_public_cases.tsv", ["case", "search", "net_order", "pin_order", "cost", "WL", "vias",
                                        "rip_ups", "labelled_points", "time_ms", "legal"], rows)
    return rows


def tiebreak_study():
    """Every net order of multi.txt (720), with and without the Lee traceback rule."""
    import itertools
    print("TIE every net order of multi.txt: how many route all nets?")
    g = load("multi")
    rows = []
    for name, search in (("dijkstra (run.py)", search_dijkstra), ("astar_parent_path", search_astar)):
        ok = sum(1 for p in itertools.permutations(g["nets"]) if route_order(g, list(p), search)[1] is None)
        rows.append([name, ok, 720])
        print(f"    {name}: {ok} of 720 orders route every net")
    write_tsv("tiebreak_multi_all_orders.tsv", ["search", "orders_that_route", "orders_tried"], rows)


# ------------------------------------------------------------------ SCALE: growth with grid size

def scaling(sizes=(10, 16, 24, 32, 48, 64), seeds=(1, 2, 3)):
    print("SCALE random grids, Dijkstra vs A* (file order, rip-up)")
    tmp = os.path.join(RESULTS, "_grid.txt")
    rows = []
    for s in sizes:
        for seed in seeds:
            with open(tmp, "w") as f:
                f.write(generate(s, max(3, s // 3), seed))
            for name, search in (("dijkstra", search_dijkstra), ("astar", search_astar_lee)):
                g = run.parse_input(tmp)
                st = []
                r = route_ripup(g, "file", search, "file", max_tries=30, stats=st)
                rows.append([s, max(3, s // 3), seed, name, r["ok"], r["cost"], r["ripups"],
                             sum(x["labelled"] for x in st), f"{r['time'] * 1000:.1f}"])
            print(f"    size {s} seed {seed}: " + " | ".join(f"{x[3]} ok={x[4]} cost={x[5]} lab={x[7]} t={x[8]}ms" for x in rows[-2:]))
    os.remove(tmp)
    write_tsv("scaling.tsv", ["size", "nets", "seed", "search", "routed", "cost", "rip_ups",
                              "labelled_points", "time_ms"], rows)
    return rows


# ------------------------------------------------------------------ plots

def plots(sweep, labelled, scale):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: tables written, plots skipped")
        return
    # R2
    fig, ax = plt.subplots(figsize=(6, 3.6))
    vcs = [r[0] for r in sweep]
    ax.bar([v - 0.2 for v in range(3)], [r[1] for r in sweep], 0.4, label="WL (wire steps)")
    ax.bar([v + 0.2 for v in range(3)], [r[2] for r in sweep], 0.4, label="vias")
    ax.set_xticks(range(3), [f"VIA_COST {v}" for v in vcs])
    ax.set_ylabel("count")
    ax.set_title("bus.txt: WL vs vias as via cost rises")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "r2_via_sweep.png"), dpi=160)
    # R4
    fig, ax = plt.subplots(figsize=(8, 3.6))
    lab = [f"{r[0]}.{r[1]}" for r in labelled]
    x = range(len(lab))
    ax.bar([i - 0.2 for i in x], [r[2] for r in labelled], 0.4, label="Dijkstra (run.py)")
    ax.bar([i + 0.2 for i in x], [r[3] for r in labelled], 0.4, label="A*")
    ax.set_xticks(list(x), lab, rotation=60)
    ax.set_xlabel("net.branch")
    ax.set_ylabel("grid points labelled")
    ax.set_title("bus.txt: points labelled per branch")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "r4_labelled.png"), dpi=160)
    # scaling
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8))
    for name in ("dijkstra", "astar"):
        sizes = sorted({r[0] for r in scale})
        lab = [statistics.mean(r[7] for r in scale if r[0] == s and r[3] == name) for s in sizes]
        tm = [statistics.mean(float(r[8]) for r in scale if r[0] == s and r[3] == name) for s in sizes]
        a1.plot(sizes, lab, "o-", label=name)
        a2.plot(sizes, tm, "o-", label=name)
    a1.set_xlabel("grid size N (N x N, N/3 nets)")
    a1.set_ylabel("points labelled (all branches)")
    a1.set_yscale("log")
    a2.set_xlabel("grid size N (N x N, N/3 nets)")
    a2.set_ylabel("routing time (ms)")
    a2.set_yscale("log")
    for a in (a1, a2):
        a.legend()
        a.grid(alpha=0.3)
    fig.suptitle("Random grids: Dijkstra vs A*, mean of 3 seeds")
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "scaling.png"), dpi=160)
    print("plots written")


if __name__ == "__main__":
    e0_baseline()
    r1_report()
    sweep = r2_via_sweep()
    r3_dr3()
    labelled, _, _ = r4_labelled()
    alternatives()
    tiebreak_study()
    scale = scaling()
    plots(sweep, labelled, scale)
    print(f"\nall results in {RESULTS}")
