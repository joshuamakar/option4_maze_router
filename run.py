
def parse_input(filename):
    width = None
    height = None
    via_cost = None

    blocked = set()
    nets = []

    with open(filename, "r", encoding="utf-8") as f:
        for raw_line in f:
            # Remove comments and surrounding whitespace.
            line = raw_line.split("#", 1)[0].strip()

            if not line:
                continue

            tokens = line.split()
            command = tokens[0]

            if command == ".grid":
                width = int(tokens[1])
                height = int(tokens[2])

            elif command == ".via_cost":
                via_cost = int(tokens[1])

            elif command == ".block":
                layer = tokens[1]
                x1, y1, x2, y2 = map(int, tokens[2:6])

                layers = (1, 2, 3) if layer == "*" else (int(layer),)

                for l in layers:
                    for x in range(x1, x2 + 1):
                        for y in range(y1, y2 + 1):
                            blocked.add((x, y, l))

            elif command == ".net":
                name = tokens[1]
                coordinates = list(map(int, tokens[2:]))

                pins = []
                for i in range(0, len(coordinates), 2):
                    x = coordinates[i]
                    y = coordinates[i + 1]
                    pins.append((x, y, 1))

                nets.append({
                    "name": name,
                    "pins": pins
                })

            else:
                raise ValueError(f"Unknown command: {command}")

    if width is None or height is None or via_cost is None:
        raise ValueError("Missing grid dimensions or via cost")

    return {
        "width": width,
        "height": height,
        "via_cost": via_cost,
        "blocked": blocked,
        "nets": nets
    }

def preferred_direction(layer):# layer 1 we can go east and west, layer 2 we can go north and south, layer 3 we can east and west
    if layer == 1 or layer == 3:
        return [(1, 0), (-1, 0)]  # East and West
    elif layer == 2:
        return [(0, 1), (0, -1)]  # North and South
    else:
        raise ValueError(f"Invalid layer: {layer}")




def is_legal_move(grid, x_old, x_next, y_old, y_next,layer_old, layer_next, used):


    if layer_next not in (1, 2, 3):
        return False
    if not (0 <= x_next < grid["width"] and 0 <= y_next < grid["height"]):
        return False
    if (x_next, y_next, layer_next) in grid["blocked"]:
        return False
    if (x_next, y_next, layer_next) in used:
        return False
    if layer_old==layer_next and (x_next-x_old, y_next-y_old) not in preferred_direction(layer_next):
        return False
    if layer_old!=layer_next and (x_next-x_old, y_next-y_old) !=(0, 0):
        return False
    if abs(layer_old - layer_next) > 1:
        return False
    return True

def dijkstra(grid, start, end):
    # Placeholder for Dijkstra's algorithm implementation
    pass




def format_routes(routes):
    lines = []

    for route in routes:
        name = route["name"]
        branches = route["branches"]

        wl = 0
        vias = 0

        lines.append(f"NET {name}")

        for branch in branches:
            lines.append("BRANCH")

            for x, y, layer in branch:
                lines.append(f"{x} {y} {layer}")

            for p1, p2 in zip(branch, branch[1:]):
                x1, y1, l1 = p1
                x2, y2, l2 = p2

                if l1 != l2:
                    vias += 1
                else:
                    wl += 1

        lines.append("END")
        lines.append(f"WL {wl} VIAS {vias}")

    return "\n".join(lines) + "\n"
