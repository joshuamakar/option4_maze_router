"""Grids built from the handout's description of the three hidden cases.

    python3 experiments/hidden_style.py

The hidden test files were not available, so this makes one grid for each
description in the handout and routes it with the submitted run.py:
  A  12 x 9 grid with a block on a straight path
  B  20 x 14 grid with 13 nets and via cost 3
  C  22 x 12 grid split by a wall on every layer with two narrow gaps
     that most nets must cross
For each grid it checks the routing with the course grader's DR1-DR3
checker, prints the cost, rip-ups and run time, and draws it. There is no
reference cost for these grids, so there is no bound to compare against.
Writes experiments/results/hidden_style_<A|B|C>.txt, .routes, .svg and
hidden_style.tsv.
"""
import os
import random
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RESULTS, ROOT, grade, write_tsv


def free_point(width, height, blocked, used, rnd, x_from=0, x_to=None):
    """A random M1 point that is not blocked and not next to another pin."""
    if x_to is None:
        x_to = width
    while True:
        p = (rnd.randrange(x_from, x_to), rnd.randrange(height))
        if p in blocked:
            continue
        close = False
        for q in used:
            if abs(p[0] - q[0]) <= 1 and abs(p[1] - q[1]) <= 1:
                close = True
        if not close:
            used.add(p)
            return p


def net_line(name, pins):
    text = f".net {name}"
    for x, y in pins:
        text += f" {x} {y}"
    return text


def grid_a(seed):
    """12 x 9: a block sits on the straight path of the first net."""
    rnd = random.Random(seed)
    lines = [".grid 12 9", ".via_cost 2", ".block 1 5 2 6 6"]
    blocked = set()
    for x in (5, 6):
        for y in range(2, 7):
            blocked.add((x, y))
    used = {(1, 4), (10, 4)}
    lines.append(net_line("A0", [(1, 4), (10, 4)]))      # straight path through the block
    for k in range(1, 5):
        pins = []
        for _ in range(rnd.choice([2, 2, 3])):
            pins.append(free_point(12, 9, blocked, used, rnd))
        lines.append(net_line(f"A{k}", pins))
    return lines


def grid_b(seed):
    """20 x 14, 13 nets of 2 to 4 pins, via cost 3, three small blocks."""
    rnd = random.Random(seed)
    lines = [".grid 20 14", ".via_cost 3"]
    blocked = set()
    for _ in range(3):
        x = rnd.randint(2, 15)
        y = rnd.randint(2, 10)
        layer = rnd.choice("123*")
        lines.append(f".block {layer} {x} {y} {x + 2} {y + 1}")
        if layer == "1" or layer == "*":
            for a in range(x, x + 3):
                for b in range(y, y + 2):
                    blocked.add((a, b))
    used = set()
    for k in range(13):
        pins = []
        for _ in range(rnd.choice([2, 2, 3, 4])):
            pins.append(free_point(20, 14, blocked, used, rnd))
        lines.append(net_line(f"B{k}", pins))
    return lines


def grid_c(seed, nets=5):
    """22 x 12, a wall at x = 10..11 on every layer with two gaps 2 rows high.
    All nets but the last cross the wall (one pin on each side)."""
    rnd = random.Random(seed)
    lines = [".grid 22 12", ".via_cost 2"]
    gap1, gap2 = rnd.choice([(2, 8), (3, 8), (2, 9)])
    blocked = set()
    for y1, y2 in [(0, gap1 - 1), (gap1 + 2, gap2 - 1), (gap2 + 2, 11)]:
        if y1 <= y2:
            lines.append(f".block * 10 {y1} 11 {y2}")
            for x in (10, 11):
                for y in range(y1, y2 + 1):
                    blocked.add((x, y))
    used = set()
    for k in range(nets):
        if k < nets - 1:
            left = free_point(22, 12, blocked, used, rnd, 0, 9)
            right = free_point(22, 12, blocked, used, rnd, 13, 22)
            pins = [left, right]
        else:
            pins = [free_point(22, 12, blocked, used, rnd), free_point(22, 12, blocked, used, rnd)]
        lines.append(net_line(f"C{k}", pins))
    return lines


def run_py(args):
    """Run the submitted run.py like the grader does. Returns (stdout, stderr, seconds)."""
    start = time.perf_counter()
    p = subprocess.run([sys.executable, os.path.join(ROOT, "run.py")] + args,
                       capture_output=True, text=True, cwd=ROOT, timeout=120)
    return p.stdout, p.stderr, time.perf_counter() - start, p.returncode


def main():
    cases = [("A", "12 x 9, block on a straight path", grid_a(1)),
             ("B", "20 x 14, 13 nets, via cost 3", grid_b(1)),
             ("C", "22 x 12, wall with two gaps", grid_c(1))]
    rows = []
    for name, description, lines in cases:
        grid_file = os.path.join(RESULTS, f"hidden_style_{name}.txt")
        routes_file = os.path.join(RESULTS, f"hidden_style_{name}.routes")
        with open(grid_file, "w") as f:
            f.write(f"# made by experiments/hidden_style.py: {description}\n")
            f.write("\n".join(lines) + "\n")

        out, err, seconds, code = run_py(["route", grid_file])
        if code != 0:
            print(f"{name}: run.py failed: {err.strip().splitlines()[-1]}")
            rows.append([name, description, "", "", "", "", "", "failed", f"{seconds * 1000:.0f}"])
            continue
        with open(routes_file, "w") as f:
            f.write(out)

        # legality and cost, with the course grader's own checker
        W, H, via_cost, blocks, nets = grade.o5_parse(grid_file)
        cost, message = grade.o5_check(W, H, via_cost, blocks, nets, out)
        if cost is None:
            legal = "ILLEGAL: " + message
        else:
            legal = "legal"

        # totals and rip-ups
        wl = 0
        vias = 0
        for line in out.splitlines():
            if line.startswith("WL "):
                parts = line.split()
                wl += int(parts[1])
                vias += int(parts[3])
        rip_ups = ""
        for line in err.splitlines():
            if line.startswith("Number of rip ups:"):
                rip_ups = line.split(":", 1)[1].strip()

        svg, err2, _, _ = run_py(["draw", grid_file, routes_file])
        with open(os.path.join(RESULTS, f"hidden_style_{name}.svg"), "w") as f:
            f.write(svg)

        row = [name, description, len(nets), cost, wl, vias, rip_ups, legal, f"{seconds * 1000:.0f}"]
        rows.append(row)
        print(f"{name}: {description}: {len(nets)} nets, cost {cost} (WL {wl} + {via_cost} x {vias} vias), "
              f"{rip_ups} rip-ups, {legal}, {seconds * 1000:.0f} ms")
    write_tsv("hidden_style.tsv", ["grid", "description", "nets", "cost", "WL", "vias", "rip_ups",
                                   "legality", "time_ms"], rows)


if __name__ == "__main__":
    main()
