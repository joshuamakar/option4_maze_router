# AI Usage Disclosure

I used ChatGPT as a learning and debugging assistant during the development of my maze router.

AI assistance included:
- Explaining Python syntax and concepts, including dictionaries, sets, lists, loops, and priority queues.
- Providing support code for input parsing, output formatting, and command-line handling.
- Reviewing my code, identifying syntax and logical errors, and suggesting corrections.
- Explaining Dijkstra's algorithm, traceback, multi-pin tree growth, and how to test the implementation.

I personally implemented the core routing logic, including legal movement checks, Dijkstra's shortest-path search, traceback, and multi-pin tree growth, with iterative AI feedback.

I tested the final implementation using the provided grading script and passed all three Checkpoint 1 core cases (`open`, `block`, and `tree`).

AI was used for guidance, explanation, code review, and supporting utilities rather than generating the core routing algorithm.


## 5 December 2026: Claude (Anthropic)

| Date | Tool | What I asked | What I kept |
|---|---|---|---|
| 2026-12-05 | Claude | Explain what was left for the final submission | A plan only, no code |
| 2026-12-05 | Claude | Write the `draw` visualization (support code) | `draw.py` in full, and the six `draw` lines at the top of `main()` in `run.py` |
| 2026-12-05 | Claude | Explain how rip-up and re-route could work | The idea in words: move the net that failed to the front and route again, print in file order, cap the number of tries. I wrote `route_in_order` and the rip-up loop in `route_all` myself |
| 2026-12-05 | Claude | Review my rip-up code | Two fixes I typed myself: print the rip-up count and the order to stderr so the graded output stays exact, and print the net names instead of the routes. Also fixed an import line my editor had changed |
| 2026-12-05 | Claude | Write the alternatives study (support code in `experiments/`) | All of `experiments/`: `common.py` (A* search, net and pin orders, instrumented copy of my routing loop), `run_all.py`, `gen_grids.py`, `README.md`. The results in `experiments/results/` come from running it on my laptop against my `run.py` |
| 2026-12-05 | Claude | Rewrite `draw.py` and `experiments/` in simpler Python so I can read and explain them | The rewritten files; checked that every output is identical to before |
| 2026-12-05 | Claude | Make the slide decks from my results | `slides.pdf` and `presentation.pdf`: wording and layout. Every number, plot and picture comes from my own `run.py`, `draw` and experiment runs |

The core algorithm in `run.py` (legal moves, Dijkstra search, traceback, multi-pin trees, rip-up and re-route) is my own code.
| 2026-12-06 | Claude | Shorten the presentation to 5 minutes; run the released hidden tests; add the results to both decks; build grids like the hidden cases | New `presentation.pdf` and slide 18 of `slides.pdf`; `experiments/hidden_style.py`; the hidden-test outputs and pictures in `experiments/results/hidden/` |