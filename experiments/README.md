# Alternatives study: maze router (Option 4)

Everything here imports the submitted `run.py` (its `parse_input`, `is_legal_move`,
`dijkstra`, `traceback`, `format_routes`), so the baseline is exactly the graded router.
`run.py` itself is not changed by anything in this folder. Legality of every routing is
checked with the course grader's own checker (`grade.o5_check`).

## How to run

From the repository root (Python 3.10+; `matplotlib` only for the plots):

```
pip install matplotlib
python3 experiments/run_all.py
```

It takes about 20 seconds and writes everything to `experiments/results/`.
To make a random test grid by hand:

```
python3 experiments/gen_grids.py SIZE NETS SEED > grid.txt
```

## Files

| File | What it is |
|---|---|
| `common.py` | Instrumented copy of the routing loop with a pluggable search, pin order and net order; the A* search; helpers |
| `run_all.py` | Runs every experiment and report item, writes tables (TSV), SVGs and plots |
| `gen_grids.py` | Random grid generator for the scaling experiment |
| `hidden_style.py` | Builds and routes grids that follow the handout's description of the hidden cases |

## Experiments and outputs

| Id | Question | Output |
|---|---|---|
| E0 | Does the experiment harness reproduce `run.py` exactly? (sanity check, asserts) | console |
| R1 | Report 1: cost, WL, vias, successful net order, rip-ups on `multi` and `bus` | `r1_summary.tsv` |
| R2 | Report 2: `bus.txt` with VIA_COST 1, 2, 5 | `r2_via_sweep.tsv`, `r2_via_sweep.png` |
| R3 | Report 3: where DR3 forced a detour. Replays `bus.txt` in the order that succeeded and, for every branch, searches once with and once without the DR3 check from the same state | `r3_dr3_detours.tsv`, `bus.svg`, `bus_dr3_<net>.svg` (dashed = route without DR3) |
| R4 | Report 4: grid points labelled per branch, Dijkstra vs A* | `r4_labelled_per_branch.tsv`, `r4_labelled.png` |
| ALT | Alternatives on the public cases: 3 searches x 3 first net orders x 3 pin orders | `alt_public_cases.tsv` |
| TIE | Every one of the 720 net orders of `multi.txt`: how many route all nets, with the Lee traceback vs A*'s own parent-pointer paths | `tiebreak_multi_all_orders.tsv` |
| SCALE | Random N x N grids (N = 10 ... 64, N/3 nets, 3 seeds): effort (labelled points, time) of Dijkstra vs A*, and quality (total cost) and time of the net-order and pin-order alternatives as size grows | `scaling.tsv`, `scaling.png`, `scaling_cost.png` |
| - | The machine the timings were measured on | `machine.txt` |
| HIDDEN-STYLE | `python3 experiments/hidden_style.py`: one grid for each hidden case the handout describes (12 x 9 with a block on a straight path; 20 x 14, 13 nets, via cost 3; 22 x 12 split by a wall with two gaps), routed by `run.py`, checked with the grader's DR1-DR3 checker and drawn. These are my own grids, not the hidden files, and have no reference cost | `hidden_style.tsv`, `hidden_style_<A\|B\|C>.txt/.routes/.svg` |

## The alternatives

1. **A\* search toward the target pin** (Hart, Nilsson, Raphael 1968). Same moves and costs
   as the router, plus an admissible lower bound
   `h = |dx| + |dy| + VIA_COST x (vias still needed)`, where the vias still needed are
   `l - 1` to get back to M1, or 2 if the point is on M1 but must change y (M1 cannot run
   north-south). The search stops as soon as the target pin is taken off the queue.
   Two versions:
   - `astar_lee_traceback`: runs the submitted N-E-S-W-Up-Down traceback on A*'s exact
     (closed) labels. It gives byte-identical routes to `run.py` on every public case and
     every random grid, so it isolates the search effort.
   - `astar_parent_path`: rebuilds the path from A*'s parent pointers (ties broken by
     queue order instead of the Lee rule).
2. **Other first net orders** before rip-up: shortest nets first and longest nets first
   (by the half-perimeter of the pins' bounding box), instead of file order.
3. **Other pin orders** for multi-pin nets (allowed in the full cases): minimum-spanning-tree
   order (Prim's order from the first pin) and the best of all permutations.

Rip-up is the same in every run: the net that fails moves to the front, up to 99 tries.

## References

- C. Y. Lee, "An algorithm for path connections and its applications," IRE Trans. Electronic Computers, EC-10(3), 1961.
- P. E. Hart, N. J. Nilsson, B. Raphael, "A formal basis for the heuristic determination of minimum cost paths," IEEE Trans. Systems Science and Cybernetics, 4(2), 1968.
- F. O. Hadlock, "A shortest path algorithm for grid graphs," Networks, 7(4), 1977.
- L. McMurchie and C. Ebeling, "PathFinder: a negotiation-based performance-driven router for FPGAs," FPGA 1995.
- matplotlib (J. D. Hunter, "Matplotlib: A 2D graphics environment," Computing in Science & Engineering, 2007) for the plots only.
