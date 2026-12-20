# FEAR-NCO: the study

Several emergency vehicles on their way at once, needing the same junctions:
what should the traffic lights do? FEAR-NCO (Network-wide Coordinated
Optimization) plans their order, routes and green times together and asks other
drivers to keep off their roads. The method itself, and what is new in it, is in
[METHOD.md](METHOD.md).

The results are in the control room: simulation page, **Traffic Test Suite →
Research results**. That page is built from the files here.

## What was run

| Study | Simulator | What is compared | Results |
|---|---|---|---|
| **Main** | SUMO | 6 methods, with 1 or 10 emergencies or 8 going to one place, in normal and heavy traffic, 20 runs each | `results/main.jsonl` |
| **Simple rules** | SUMO | The usual rules, turning lights green 1 or 3 junctions ahead | `results/simple.jsonl` |
| **Parts** | SUMO | FEAR-NCO with one part switched off at a time | `results/parts.jsonl` |
| **Compliance** | SUMO | 0 to 100% of drivers follow the advice | `results/comply.jsonl` |
| **Ghaziabad** | FEAR's engine | 4 signal modes on the real map, 3 morning rushes with 60 emergencies an hour | `results/ghaziabad.json` |
| **Ghaziabad, early warning** | FEAR's engine | Drivers ahead of an emergency vehicle told to pull over, from 300 or 600 m | `results/ghaziabad_warning.json` |
| **Ghaziabad, standby points** | FEAR's engine | Police cars and fire engines that also wait at 2 extra places | `results/ghaziabad_standby.json` |

The SUMO studies use a 5 × 5 grid of junctions. `results/tables.md` has every
figure with its 95% range. Tuning used other runs (`results/tuning*.txt`), and the
code was frozen before the main study (`results/frozen.sha256`). Since then `run.py`
got two options that are off by default and `study.py` the simple-rules study;
repeating runs of the main study still gives exactly the same figures.

## Repeating it

SUMO must be installed. From this folder, with FEAR's Python:

```powershell
..\..\..\..\.venv\Scripts\python.exe study.py run main
..\..\..\..\.venv\Scripts\python.exe study.py report
```

`study.py run` also takes `parts`, `comply` and `simple`. It carries on where a
stopped run left off. `ghaziabad.py` describes its own options at the top, and
`standby.py` (which chooses the standby points) also needs numpy and scipy.

After new results, redraw the page in the control room:

```powershell
..\..\..\..\.venv\Scripts\python.exe ..\build_page.py
```

| File | What it is |
|---|---|
| `planner.py` | The decision: conflicts, order, routes, green times |
| `run.py` | One SUMO run of one method |
| `grid.py` | The road network and the traffic |
| `study.py` | The SUMO studies, their measures and tests |
| `ghaziabad.py`, `standby.py` | The studies on the real map |
| `test_planner.py` | Checks the planner against trying out every order |
| `dev.py` | Tuning runs |

The version that runs in FEAR's engine, and so in the test suite, is
`backend/engine/traffic/nco.hpp`. SUMO runs in the test suite have their own
short version in `testsuite/sumo/sumo_run.py`. Both are simpler than `planner.py`.
