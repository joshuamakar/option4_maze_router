"""Draw a routing as an SVG picture.

Usage (through run.py):   python3 run.py draw FILE ROUTES

FILE is the input grid and ROUTES is a file in the output format of
"python3 run.py route FILE". The picture has one panel per layer (M1, M2, M3)
showing the grid, the blocks, each net's wires in its own colour, every via
on both layers it joins, the pins, and a legend with each net's pin count,
WL and via count.

This file only draws. It does no routing.
"""

CELL = 26        # size of one grid square in pixels
PAD = 30         # margin around each panel
GAP = 40         # space between two panels
LEGEND_W = 260   # width of the legend on the right

COLORS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4",
          "#f032e6", "#9a6324", "#469990", "#808000", "#000075", "#e6beff",
          "#800000", "#aaffc3", "#ffd8b1", "#fabebe"]

LAYER_NAME = {1: "M1 (east-west)", 2: "M2 (north-south)", 3: "M3 (east-west)"}


def escape(text):
    """Make text safe to put inside SVG (same as html.escape)."""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    text = text.replace('"', "&quot;")
    text = text.replace("'", "&#x27;")
    return text


def parse_design(filename):
    """Read the input file. Returns (W, H, via_cost, blocks, nets).
    blocks[layer] is a set of (x, y); nets is a list of (name, list of (x, y) pins)."""
    W = 0
    H = 0
    via_cost = 1
    blocks = {1: set(), 2: set(), 3: set()}
    nets = []
    with open(filename, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0]   # drop comments
            t = line.split()
            if len(t) == 0:
                continue
            if t[0] == ".grid":
                W = int(t[1])
                H = int(t[2])
            elif t[0] == ".via_cost":
                via_cost = int(t[1])
            elif t[0] == ".block":
                if t[1] == "*":
                    layers = [1, 2, 3]
                else:
                    layers = [int(t[1])]
                x1, y1, x2, y2 = int(t[2]), int(t[3]), int(t[4]), int(t[5])
                for l in layers:
                    for x in range(min(x1, x2), max(x1, x2) + 1):
                        for y in range(min(y1, y2), max(y1, y2) + 1):
                            blocks[l].add((x, y))
            elif t[0] == ".net":
                pins = []
                for i in range(2, len(t), 2):
                    pins.append((int(t[i]), int(t[i + 1])))
                nets.append((t[1], pins))
    return W, H, via_cost, blocks, nets


def parse_routes(filename):
    """Read a routes file. Returns a dict: net name -> {"branches", "wl", "vias"}.
    Each branch is a list of (x, y, layer) points."""
    routes = {}
    current = None
    with open(filename, encoding="utf-8") as f:
        for line in f:
            t = line.split()
            if len(t) == 0:
                continue
            if t[0] == "NET":
                if t[1] not in routes:
                    routes[t[1]] = {"branches": [], "wl": 0, "vias": 0}
                current = routes[t[1]]
            elif t[0] == "BRANCH":
                current["branches"].append([])
            elif t[0] == "END":
                continue
            elif t[0] == "WL":
                current["wl"] = int(t[1])
                current["vias"] = int(t[3])
            else:
                point = (int(t[0]), int(t[1]), int(t[2]))
                current["branches"][-1].append(point)
    return routes


def draw_svg(design_file, routes_file):
    """Return the SVG picture as one string."""
    W, H, via_cost, blocks, nets = parse_design(design_file)
    routes = parse_routes(routes_file)

    panel_w = W * CELL
    panel_h = H * CELL
    total_w = 3 * (panel_w + 2 * PAD) + 2 * GAP + LEGEND_W
    total_h = panel_h + 2 * PAD + 60

    # one colour per net, in file order
    color = {}
    for i in range(len(nets)):
        name = nets[i][0]
        color[name] = COLORS[i % len(COLORS)]

    out = []
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
               f'width="{total_w}" height="{total_h}" font-family="sans-serif">')
    out.append(f'<rect x="0" y="0" width="{total_w}" height="{total_h}" fill="white"/>')

    # title line with the totals
    total_wl = 0
    total_vias = 0
    for name in routes:
        total_wl += routes[name]["wl"]
        total_vias += routes[name]["vias"]
    file_name = design_file.split("/")[-1]
    out.append(f'<text x="{PAD}" y="22" font-size="16" font-weight="bold">'
               f'{escape(file_name)}: {W} x {H} grid, VIA_COST {via_cost}, '
               f'total WL {total_wl}, vias {total_vias}, cost {total_wl + via_cost * total_vias}</text>')

    top = 40 + PAD   # y of the top edge of every panel

    for panel_index in range(3):
        layer = panel_index + 1
        left = panel_index * (panel_w + 2 * PAD + GAP)   # x where this panel's area starts

        # centre of grid point (x, y) in pixels; y grows north, SVG y grows down
        def px(x):
            return left + PAD + x * CELL + CELL / 2

        def py(y):
            return top + (H - 1 - y) * CELL + CELL / 2

        # panel title and frame
        out.append(f'<text x="{left + PAD}" y="{top - 8}" font-size="14" font-weight="bold">'
                   f'{LAYER_NAME[layer]}</text>')
        out.append(f'<rect x="{left + PAD}" y="{top}" width="{panel_w}" height="{panel_h}" '
                   f'fill="#fafafa" stroke="#333" stroke-width="1"/>')

        # grid lines
        for x in range(W + 1):
            gx = left + PAD + x * CELL
            out.append(f'<line x1="{gx}" y1="{top}" x2="{gx}" y2="{top + panel_h}" stroke="#ddd" stroke-width="0.5"/>')
        for y in range(H + 1):
            gy = top + y * CELL
            out.append(f'<line x1="{left + PAD}" y1="{gy}" x2="{left + PAD + panel_w}" y2="{gy}" stroke="#ddd" stroke-width="0.5"/>')

        # axis numbers
        for x in range(W):
            out.append(f'<text x="{px(x)}" y="{top + panel_h + 14}" font-size="9" text-anchor="middle" fill="#666">{x}</text>')
        for y in range(H):
            out.append(f'<text x="{left + PAD - 6}" y="{py(y) + 3}" font-size="9" text-anchor="end" fill="#666">{y}</text>')

        # blocks on this layer
        for (x, y) in sorted(blocks[layer]):
            out.append(f'<rect x="{left + PAD + x * CELL}" y="{top + (H - 1 - y) * CELL}" '
                       f'width="{CELL}" height="{CELL}" fill="#555" opacity="0.75"/>')

        # wires and vias, net by net
        for name, pins in nets:
            if name not in routes:
                continue
            c = color[name]
            for branch in routes[name]["branches"]:
                for k in range(len(branch) - 1):
                    p = branch[k]
                    q = branch[k + 1]
                    if p[2] == layer and q[2] == layer:
                        # a wire step on this layer
                        out.append(f'<line x1="{px(p[0])}" y1="{py(p[1])}" x2="{px(q[0])}" '
                                   f'y2="{py(q[1])}" stroke="{c}" stroke-width="5" stroke-linecap="round"/>')
                    elif p[2] != q[2] and (p[2] == layer or q[2] == layer):
                        # a via that touches this layer: drawn on both layers it joins
                        cut = f"{min(p[2], q[2])}-{max(p[2], q[2])}"
                        out.append(f'<rect x="{px(p[0]) - 7}" y="{py(p[1]) - 7}" width="14" height="14" '
                                   f'fill="{c}" stroke="black" stroke-width="2.5">'
                                   f'<title>via {name} {cut} at {p[0]},{p[1]}</title></rect>')

        # pins are all on M1; the number is the order the pin joins the tree
        if layer == 1:
            for name, pins in nets:
                for k in range(len(pins)):
                    x, y = pins[k]
                    out.append(f'<circle cx="{px(x)}" cy="{py(y)}" r="8" fill="white" '
                               f'stroke="{color[name]}" stroke-width="3"/>')
                    out.append(f'<text x="{px(x)}" y="{py(y) + 3}" font-size="8" '
                               f'text-anchor="middle">{k + 1}</text>')

    # legend: one line per net, then the symbols
    lx = 3 * (panel_w + 2 * PAD + GAP)
    ly = 40 + PAD
    out.append(f'<text x="{lx}" y="{ly - 8}" font-size="14" font-weight="bold">Nets</text>')
    for i in range(len(nets)):
        name, pins = nets[i]
        if name in routes:
            wl = routes[name]["wl"]
            vias = routes[name]["vias"]
            status = ""
        else:
            wl = 0
            vias = 0
            status = " UNROUTED"
        yy = ly + 10 + i * 20
        out.append(f'<rect x="{lx}" y="{yy - 10}" width="14" height="14" fill="{color[name]}"/>')
        out.append(f'<text x="{lx + 20}" y="{yy + 2}" font-size="12">{escape(name)} : '
                   f'{len(pins)} pins, WL {wl}, vias {vias}{status}</text>')
    yy = ly + 20 + len(nets) * 20
    out.append(f'<circle cx="{lx + 7}" cy="{yy}" r="6" fill="white" stroke="black" stroke-width="2"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 4}" font-size="11">pin (number = join order)</text>')
    out.append(f'<rect x="{lx}" y="{yy + 14}" width="14" height="14" fill="#ccc" stroke="black" stroke-width="2.5"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 25}" font-size="11">via (shown on both layers)</text>')
    out.append(f'<rect x="{lx}" y="{yy + 36}" width="14" height="14" fill="#555" opacity="0.75"/>')
    out.append(f'<text x="{lx + 20}" y="{yy + 47}" font-size="11">block</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"
