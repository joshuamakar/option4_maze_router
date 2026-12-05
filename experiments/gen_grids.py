"""Random test-grid generator for the scaling experiment.

    python3 experiments/gen_grids.py SIZE NETS SEED > grid.txt

Makes a SIZE x SIZE grid with VIA_COST 2, a few random blocks on random
layers, and NETS nets of 2 to 4 pins on free M1 points. Pins are kept at
least 2 apart so nets do not wall each other in from the start.
The same SIZE, NETS and SEED always give the same file.
"""
import random
import sys


def too_close(p, used):
    """True if p touches (or is) a pin already placed, diagonals included."""
    for q in used:
        if abs(p[0] - q[0]) <= 1 and abs(p[1] - q[1]) <= 1:
            return True
    return False


def generate(size, nets, seed, via_cost=2):
    rnd = random.Random(seed)
    lines = [f"# random grid: size {size}, {nets} nets, seed {seed}",
             f".grid {size} {size}",
             f".via_cost {via_cost}"]

    # blocks: size/6 rectangles, each up to size/6 on a side
    blocked = set()      # (x, y) blocked on M1, where the pins go
    max_side = max(1, size // 6)
    for _ in range(max(1, size // 6)):
        w = rnd.randint(1, max_side)
        h = rnd.randint(1, max_side)
        x = rnd.randint(1, size - w - 1)
        y = rnd.randint(1, size - h - 1)
        layer = rnd.choice(["1", "2", "3", "*"])
        lines.append(f".block {layer} {x} {y} {x + w - 1} {y + h - 1}")
        if layer == "1" or layer == "*":
            for a in range(x, x + w):
                for b in range(y, y + h):
                    blocked.add((a, b))

    # nets
    used = set()
    for k in range(nets):
        npins = rnd.choice([2, 2, 3, 4])     # 2 pins is twice as likely
        pins = []
        while len(pins) < npins:
            p = (rnd.randrange(size), rnd.randrange(size))
            if p in blocked or too_close(p, used):
                continue
            used.add(p)
            pins.append(p)
        text = f".net R{k + 1}"
        for x, y in pins:
            text += f" {x} {y}"
        lines.append(text)

    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    size = int(sys.argv[1])
    nets = int(sys.argv[2])
    seed = int(sys.argv[3])
    sys.stdout.write(generate(size, nets, seed))
