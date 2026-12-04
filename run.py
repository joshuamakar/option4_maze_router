#cp1 all tests passed
import heapq
import sys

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
        return [(1, 0), (-1, 0)]  
    elif layer == 2:
        return [(0, 1), (0, -1)] 
    else:
        raise ValueError(f"Invalid layer: {layer}")




def is_legal_move(grid, x_old, x_next, y_old, y_next,layer_old, layer_next, used,via_from_1_to_2,via_from_2_to_3):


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
    if abs(layer_next-layer_old)==1:
        if max(layer_old,layer_next)==2:
            vias_to_check=via_from_1_to_2
        else:
            vias_to_check=via_from_2_to_3    
        for x,y in vias_to_check:
            if abs(x_next-x)<=1 and abs(y_next-y)<=1:
                return False

    return True

def dijkstra(grid, tree,forbidden,via_from_1_to_2,via_from_2_to_3):

   
   

   
   priority_queue = [] #priority queue
   distance = {} # distance dictinooary 
   used= forbidden
   possible_moves_layer_1 = [(1, 0, 1), (-1, 0, 1), (0, 0, 2)] # possible moves for layer 1
   possible_moves_layer_2 = [(0, 1, 2), (0, -1, 2), (0, 0, 1), (0, 0, 3)] # possible moves for layer 2
   possible_moves_layer_3 = [(1, 0, 3), (-1, 0, 3), (0, 0, 2)] # possible moves for layer 3
   for (x, y, layer) in tree:
    heapq.heappush(priority_queue, (0, x, y, layer))
    distance[(x, y, layer)] = 0 

   while priority_queue:
       (cost, x, y, layer) = heapq.heappop(priority_queue)
       if(distance.get((x,y,layer))<cost):
           continue

       if layer==1:
            possible_moves = possible_moves_layer_1
       elif layer==2:
            possible_moves = possible_moves_layer_2
       elif layer==3:
            possible_moves = possible_moves_layer_3

       for dx,dy,layer_new in possible_moves:

           x_new=x+dx
           y_new=y+dy
           if not (is_legal_move(grid,x,x_new,y,y_new,layer,layer_new,used,via_from_1_to_2,via_from_2_to_3)):
               continue
           if (layer!=layer_new):
               newcost=cost+grid["via_cost"]
           else:
               newcost=cost+1

           if(newcost<distance.get((x_new,y_new,layer_new),float("inf"))):
                distance[(x_new, y_new, layer_new)]=newcost
                heapq.heappush(priority_queue, (newcost, x_new, y_new, layer_new))

   return distance               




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

def traceback(target,tree,grid,distance,via_from_1_to_2,via_from_2_to_3):
        x,y,layer=target
        path=[]
        path.append(target)
        neighbors=[(0,1,0),(1,0,0),(0,-1,0),(-1,0,0),(0,0,1),(0,0,-1)]
        while((x,y,layer) not in tree):
          for i in range(6):
            if (i>3):
                move_cost=grid["via_cost"]
            else:
                move_cost=1
            current_x= x+neighbors[i][0]
            current_y= y+neighbors[i][1]
            current_layer= layer+neighbors[i][2]   
            current_neighbor=(current_x,current_y,current_layer)
            if not (0<=current_x<grid["width"] and 0<=current_y<grid["height"] and 1<=current_layer<=3 and is_legal_move(grid, current_x, x, current_y, y,current_layer, layer, set(),via_from_1_to_2,via_from_2_to_3)):
               
                continue
            if(distance.get(current_neighbor,float("inf"))+move_cost==distance[(x,y,layer)]):
               path.append(current_neighbor)
               x,y,layer=current_neighbor
               break
          else:
               raise RuntimeError("No valid traceback predecessor")
               
        path.reverse()
        return path              


def route_in_order(grid,order):
    nets=order
    occupied=set()

    all_pins={}

    for net in nets:
        name =net["name"]
        pins=net["pins"]
        all_pins[name]=set(pins)

    via_from_1_to_2=set()
    via_from_2_to_3=set()  



    routes={}
    for net in nets:
        pins=net["pins"]
        branches=[]
        tree={pins[0]}

        other_net_pins=set()
        for name in all_pins:
            if name !=net["name"]:
                other_net_pins.update(all_pins[name])
        
        

        
        for i in range(1,len(pins)):
            pin=pins[i]
            forbidden=set(pins[i+1:])|occupied|other_net_pins
            distance=dijkstra(grid,tree,forbidden,via_from_1_to_2,via_from_2_to_3)
            if pin not in distance:
                return None, net["name"]
            branch=traceback(pin,tree,grid,distance,via_from_1_to_2,via_from_2_to_3)
            branches.append(branch)
            tree.update(branch)
        occupied.update(tree)
        routes[net["name"]]=branches
        for branch in branches: 
            for p1,p2 in zip(branch, branch[1:]):
                if abs(p1[2] - p2[2]) ==1:
                    if (max(p1[2],p2[2])==3):
                        via_from_2_to_3.add((p1[0],p1[1]))
                    else:
                        via_from_1_to_2.add((p1[0],p1[1]))    



    return routes,None


def route_all(grid):
    order=list(grid["nets"])
    for i in range(1,100):
        routes,name_of_net=route_in_order(grid,order)
        if name_of_net is None :
            result = []

            for net in grid["nets"]:
                result.append({
                    "name": net["name"],
                    "branches": routes[net["name"]]
                    })
            number_of_rip_ups=i-1    
            
            print(f"Number of rip ups: {number_of_rip_ups}", file=sys.stderr)

            print("Successful order:"," ".join(net["name"] for net in order),file=sys.stderr) #ai helped with this fromat for the grader
            return result
             
        else:
            for j in range(len(order)):
                if order[j]["name"]==name_of_net: 
                  net=order.pop(j)
                  if j!=0:
                    order.insert(0,net)
                  else :
                    order.append(net) 
                  break  

    raise RuntimeError ("Routing falied after 99 attemps")




    
    





        





def main():
    if len(sys.argv) == 4 and sys.argv[1] == "draw":
        import os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from draw import draw_svg
        print(draw_svg(sys.argv[2], sys.argv[3]), end="")
        return
    if len(sys.argv) != 3 or sys.argv[1] != "route":
        raise SystemExit("Usage: python3 run.py route FILE | python3 run.py draw FILE ROUTES")

    grid = parse_input(sys.argv[2])
    routes = route_all(grid)
    print(format_routes(routes), end="")



if __name__ == "__main__":
    main()