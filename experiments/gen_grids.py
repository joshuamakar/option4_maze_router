"""Random test-grid generator for the scaling experiment.

    python3 experiments/gen_grids.py SIZE NETS SEED > grid.txt

A SIZE x SIZE grid, VIA_COST 2, a few random blocks on random layers, and NETS
nets of 2-4 pins at distinct free M1 points.
"""
import random
import sys


def generate(size, nets, seed, via_cost=2):
    rnd = random.Random(seed)
    lines = [f"# random grid: size {size}, {nets} nets, seed {seed}",
             f".grid {size} {size}", f".via_cost {via_cost}"]
    blocked = set()
    for _ in range(max(1, size // 6)):
        w, h = rnd.randint(1, max(1, size // 6)), rnd.randint(1, max(1, size // 6))
        x, y = rnd.randint(1, size - w - 1), rnd.randint(1, size - h - 1)
        layer = rnd.choice(["1", "2", "3", "*"])
        lines.append(f".block {layer} {x} {y} {x + w - 1} {y + h - 1}")
        if layer in ("1", "*"):
            blocked |= {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
    used = set()
    for k in range(nets):
        npins = rnd.choice([2, 2, 3, 4])
        pins = []
        while len(pins) < npins:
            p = (rnd.randrange(size), rnd.randrange(size))
            # keep pins apart so nets do not wall each other in trivially
            if p in blocked or any(abs(p[0] - q[0]) <= 1 and abs(p[1] - q[1]) <= 1 for q in used):
                continue
            used.add(p)
            pins.append(p)
        lines.append(f".net R{k + 1} " + " ".join(f"{x} {y}" for x, y in pins))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    size, nets, seed = map(int, sys.argv[1:4])
    sys.stdout.write(generate(size, nets, seed))
