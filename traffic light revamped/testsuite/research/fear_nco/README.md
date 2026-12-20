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
| `compare_cpp.py` | Checks that the engine's planner decides exactly as `planner.py` does |
| `dev.py` | Tuning runs |

## Two versions of FEAR-NCO

The test suite and the live simulation have both, as two signal modes:

- **FEAR-NCO** (`nco`) is the lighter version,
  `backend/engine/traffic/nco.hpp`. The Ghaziabad studies used it.
- **FEAR-NCO full planner** (`planner`) is the study's method. FEAR's engine has it in
  C++ (`planner.hpp` decides, `planner_mode.hpp` carries it out on a real map); SUMO
  runs use `planner.py` itself (`testsuite/sumo/city_planner.py`).

| | Full planner | Lighter version |
|---|---|---|
| Who goes first | Over all shared junctions together; a delay at one carries on to the next | At each vehicle's next junction with lights, on its own |
| Routes | Up to 4 per vehicle, tried together with the orders and greens | Each vehicle looks for a better way by itself |
| How often | Every 5 s | Greens every second, routes every 10 s |
| Green lead | 0, 10 or 20 s, tried within the plan | 0, 10 or 20 s, from the vehicle's own risk of being late |
| Equal risk | The plan that costs other traffic least | The vehicle that gets there first |
| Giving back lost green | A ledger per approach | None: the lights follow the queues |

The urgency classes, targets, weights and the formula for the risk of being late are
the same.

In the test suite the full planner differs from the study in three ways:

- **One approach is green at a time**, FEAR's rule for every junction. In the study two
  opposite approaches could share a green, so two emergency vehicles got in each
  other's way less often.
- **Between emergencies the lights follow the queues** as in the adaptive mode, not by
  the study's max-pressure rule. The ledger raises the weight of approaches that are
  owed green.
- **On a whole city**, vehicles whose possible routes share no light are planned
  separately, and orders at lights needed more than 5 minutes ahead are left for later
  plans. Neither can matter for the next few minutes.

So compare the modes of a test run with each other, not with the study's figures.
