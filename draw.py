"""SVG visualization for the maze router: python3 run.py draw FILE ROUTES.

Support code (AI-assisted, allowed under the course AI policy). It only reads the
input file and a routes file in the output format; it does no routing.
"""
from html import escape

CELL = 26          # pixels per grid point
PAD = 30           # margin around each panel
GAP = 40           # space between panels
LEGEND_W = 260
COLORS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4",
          "#f032e6", "#9a6324", "#469990", "#808000", "#000075", "#e6beff",
          "#800000", "#aaffc3", "#ffd8b1", "#fabebe"]
LAYER_NAME = {1: "M1 (east-west)", 2: "M2 (north-south)", 3: "M3 (east-west)"}


def parse_design(filename):
    W = H = 0
    via_cost = 1
    blocks = {1: set(), 2: set(), 3: set()}
    nets = []
    with open(filename, encoding="utf-8") as f:
        for raw in f:
            t = raw.split("#", 1)[0].split()
            if not t:
                continue
            if t[0] == ".grid":
                W, H = int(t[1]), int(t[2])
            elif t[0] == ".via_cost":
                via_cost = int(t[1])
            elif t[0] == ".block":
                layers = (1, 2, 3) if t[1] == "*" else (int(t[1]),)
                x1, y1, x2, y2 = map(int, t[2:6])
                for l in layers:
                    for x in range(min(x1, x2), max(x1, x2) + 1):
                        for y in range(min(y1, y2), max(y1, y2) + 1):
                            blocks[l].add((x, y))
            elif t[0] == ".net":
                c = list(map(int, t[2:]))
                nets.append((t[1], [(c[i], c[i + 1]) for i in range(0, len(c), 2)]))
    return W, H, via_cost, blocks, nets


def parse_routes(filename):
    """Return {net: {"branches": [[(x,y,l),...],...], "wl": n, "vias": v}}."""
    routes, cur = {}, None
    with open(filename, encoding="utf-8") as f:
        for raw in f:
            t = raw.split()
            if not t:
                continue
            if t[0] == "NET":
                cur = routes.setdefault(t[1], {"branches": [], "wl": 0, "vias": 0})
            elif t[0] == "BRANCH":
                cur["branches"].append([])
            elif t[0] == "END":
                continue
            elif t[0] == "WL":
                cur["wl"], cur["vias"] = int(t[1]), int(t[3])
            else:
                cur["branches"][-1].append(tuple(map(int, t[:3])))
    return routes


def draw_svg(design_file, routes_file):
    W, H, via_cost, blocks, nets = parse_design(design_file)
    routes = parse_routes(routes_file)
    pw, ph = W * CELL, H * CELL
    total_w = 3 * (pw + 2 * PAD) + 2 * GAP + LEGEND_W
    total_h = ph + 2 * PAD + 60
    color = {name: COLORS[i % len(COLORS)] for i, (name, _) in enumerate(nets)}

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
           f'width="{total_w}" height="{total_h}" font-family="sans-serif">',
           f'<rect x="0" y="0" width="{total_w}" height="{total_h}" fill="white"/>']

    total_wl = sum(r["wl"] for r in routes.values())
    total_v = sum(r["vias"] for r in routes.values())
    out.append(f'<text x="{PAD}" y="22" font-size="16" font-weight="bold">'
               f'{escape(design_file.split("/")[-1])}: {W} x {H} grid, VIA_COST {via_cost}, '
               f'total WL {total_wl}, vias {total_v}, cost {total_wl + via_cost * total_v}</text>')

    def px(ox, x):  # centre of grid column x in panel starting at ox
        return ox + PAD + x * CELL + CELL / 2

    def py(y):      # y grows north, SVG y grows down
        return 40 + PAD + (H - 1 - y) * CELL + CELL / 2

    for li, l in enumerate((1, 2, 3)):
        ox = li * (pw + 2 * PAD + GAP)
        top = 40 + PAD
        out.append(f'<text x="{ox + PAD}" y="{top - 8}" font-size="14" font-weight="bold">'
                   f'{LAYER_NAME[l]}</text>')
        out.append(f'<rect x="{ox + PAD}" y="{top}" width="{pw}" height="{ph}" '
                   f'fill="#fafafa" stroke="#333" stroke-width="1"/>')
        # grid lines
        for x in range(W + 1):
            gx = ox + PAD + x * CELL
            out.append(f'<line x1="{gx}" y1="{top}" x2="{gx}" y2="{top + ph}" stroke="#ddd" stroke-width="0.5"/>')
        for y in range(H + 1):
            gy = top + y * CELL
            out.append(f'<line x1="{ox + PAD}" y1="{gy}" x2="{ox + PAD + pw}" y2="{gy}" stroke="#ddd" stroke-width="0.5"/>')
        # axis labels
        for x in range(W):
            out.append(f'<text x="{px(ox, x)}" y="{top + ph + 14}" font-size="9" text-anchor="middle" fill="#666">{x}</text>')
        for y in range(H):
            out.append(f'<text x="{ox + PAD - 6}" y="{py(y) + 3}" font-size="9" text-anchor="end" fill="#666">{y}</text>')
        # blocks
        for (x, y) in sorted(blocks[l]):
            out.append(f'<rect x="{ox + PAD + x * CELL}" y="{top + (H - 1 - y) * CELL}" '
                       f'width="{CELL}" height="{CELL}" fill="#555" opacity="0.75"/>')
        # wires and vias
        for name, _pins in nets:
            r = routes.get(name)
            if not r:
                continue
            c = color[name]
            for b in r["branches"]:
                for p, q in zip(b, b[1:]):
                    if p[2] == q[2] == l:
                        out.append(f'<line x1="{px(ox, p[0])}" y1="{py(p[1])}" x2="{px(ox, q[0])}" '
                                   f'y2="{py(q[1])}" stroke="{c}" stroke-width="5" stroke-linecap="round"/>')
                    elif p[2] != q[2] and l in (p[2], q[2]):
                        cut = f"{min(p[2], q[2])}-{max(p[2], q[2])}"
                        out.append(f'<rect x="{px(ox, p[0]) - 7}" y="{py(p[1]) - 7}" width="14" height="14" '
                                   f'fill="{c}" stroke="black" stroke-width="2.5">'
                                   f'<title>via {name} {cut} at {p[0]},{p[1]}</title></rect>')
        # pins (all on M1)
        if l == 1:
            for name, pins in nets:
                for k, (x, y) in enumerate(pins):
                    out.append(f'<circle cx="{px(ox, x)}" cy="{py(y)}" r="8" fill="white" '
                               f'stroke="{color[name]}" stroke-width="3"/>')
                    out.append(f'<text x="{px(ox, x)}" y="{py(y) + 3}" font-size="8" '
                               f'text-anchor="middle">{k + 1}</text>')

    # legend
    lx = 3 * (pw + 2 * PAD + GAP)
    ly = 40 + PAD
    out.append(f'<text x="{lx}" y="{ly - 8}" font-size="14" font-weight="bold">Nets</text>')
    for i, (name, pins) in enumerate(nets):
        r = routes.get(name, {"wl": 0, "vias": 0})
        yy = ly + 10 + i * 20
        out.append(f'<rect x="{lx}" y="{yy - 10}" width="14" height="14" fill="{color[name]}"/>')
        status = "" if name in routes else " UNROUTED"
        out.append(f'<text x="{lx + 20}" y="{yy + 2}" font-size="12">{escape(name)} : '
                   f'{len(pins)} pins, WL {r["wl"]}, vias {r["vias"]}{status}</text>')
    yy = ly + 20 + len(nets) * 20
    out.append(f'<circle cx="{lx + 7}" cy="{yy}" r="6" fill="white" stroke="black" stroke-width="2"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 4}" font-size="11">pin (number = join order)</text>')
    out.append(f'<rect x="{lx}" y="{yy + 14}" width="14" height="14" fill="#ccc" stroke="black" stroke-width="2.5"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 25}" font-size="11">via (shown on both layers)</text>')
    out.append(f'<rect x="{lx}" y="{yy + 36}" width="14" height="14" fill="#555" opacity="0.75"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 47}" font-size="11">block</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"
