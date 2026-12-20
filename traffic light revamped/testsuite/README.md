# Traffic test suite

Simulates one or more days of traffic, 05:00 to 23:00. Each day runs once per
signal mode on the same map with the same trips and the same drivers. Only the
traffic signals change:

| Mode | Signals |
|---|---|
| `default` | Fixed timings. Emergency vehicles get no help. |
| `emergency` | Fixed timings, but signals turn green ahead of an emergency vehicle. |
| `density` | Timings follow the queues (the "Auto" mode), plus the same emergency priority. |
| `nco` | FEAR-NCO, its lighter version: as `density`, but where several emergencies need one junction the order with the least risk of being late is chosen, and drivers are advised to keep off the roads they need. Half of the drivers follow the advice (`--comply`). |
| `planner` | FEAR-NCO's full planner: as `nco`, but every 5 seconds the routes of all emergency vehicles and who goes first at every light on their way are settled together. |

Each mode runs on **two engines**: FEAR's own and [SUMO](https://eclipse.dev/sumo/),
the open-source simulator many traffic studies use. A result that holds on both
doesn't depend on one simulator's way of driving. One engine alone can be chosen too.

`planner` plans the same way as the FEAR-NCO study, but FEAR's junctions have one
approach green at a time, where the study's had two opposite ones.
`research/fear_nco/README.md` lists the differences between the two versions.

Every mode runs on every **area**: the whole map, a city drawn on it, or the
**5×5 grid**, a made-up town of 25 junctions with lights, 200 m apart
(`grid_map.py`). Studies of emergency vehicles and traffic lights usually compare on
such a grid: emergencies meet at its lights often, which they rarely do on the real
map. Its distances are short, so the response targets there are a third of the usual
8, 12 and 16 minutes.

It then compares the modes on trip time, congestion, delay, red-light waiting,
emergency response time and bottlenecks.

With several days, every day gets its own random seed, so its own people, trips
and emergencies. The seed is saved with that day's results, and one page
compares all days: averages, how much days differ, and whether the difference
between the modes holds up.

## Running it

### From the control room

In the simulation page (`simulation.html`), the sidebar has a **Traffic Test
Suite** section:

- **Open test suite** opens a panel over the map. On the left: the settings
  (trips per day, most vehicles on the road, days, area, **engine**, speed, hours, signal
  modes, and under *More settings* the seeds, commute share, emergencies per
  hour and the share of drivers who follow FEAR-NCO's advice), with an estimate of how
  long the run will take, and **Run test**. While a run is going, the panel
  shows each mode's simulated clock, vehicles on the road and waiting, an
  estimate of the time left, and the log. Only one run at a time.
- **Live view** beside each running simulation opens it in a new tab: the map
  with every vehicle and signal of that simulation, at real speed, faster, or
  as fast as the test runs. Click a vehicle to follow it. The page asks the
  simulation for a few seconds of its traffic at a time, so at real speed the
  clock jumps ahead between them. Watching doesn't change the results.
  To watch a day without a test run, and to dispatch vehicles in it, use the
  sidebar's **Simulation** section: it takes the same settings.
- The **log** keeps every line of the run. **Copy log** copies all of it.
- **Stop and show the results so far** ends a run early. Its results are worked
  out up to the time that every signal mode on an engine has simulated, and the
  dashboard says so. Trips still on the road then count as not arrived. If the
  computer went down during a run, the panel offers **Work out its results**:
  the simulations save what they have every 10 minutes.
- **View results** lists every finished run (newest first). Choosing one opens
  its dashboard in the panel; the **Heatmap** tab shows its heatmap, and
  **Open in new tab** opens the page on its own. For a run of several days, a
  second list picks one day or all of them. For a run on both engines, another
  list shows FEAR's results, SUMO's, or the two compared.
- **Research results** shows the FEAR-NCO study (`research/`).
- **Add days** simulates more days for the run on view, with the same settings
  and map and new seeds, and adds them to its comparison. The earlier days are
  not run again. It also continues a run that was stopped: finished days are
  kept, only the day in progress is lost. Runs made before this feature can't
  be extended, because the engine has changed since.

The panel is served by `serve.py` (`/api/testsuite/runs`, `status`, `start`,
`add-days`, `stop`, `process`, `log`, `live`; the pages under `/testsuite-results/`). A run started there keeps
going if the browser is closed, and its log is `results/.<run>.run.log`.

### From a terminal

Double-click **`Run traffic test.bat`**, or:

```powershell
cd "traffic light revamped"
..\.venv\Scripts\python.exe testsuite\run_suite.py
```

It asks for:

- **Trips per day**: any number (default 100,000).
- **Most vehicles on the road at once**: further trips wait to leave. `0` = no
  limit (the default).
- **Days to simulate**.
- **Engine**: `both`, `fear` or `sumo` (asked only when SUMO is installed).
- **Area to simulate**: one of the cities (jurisdictions) drawn in the map editor, `all`,
  or `5x5 grid`.
- **Speed**: `1`, `2`, `4` ... times real time, or `max`. At `1` the day takes
  18 hours. Physics always runs in 0.05 s steps, so the speed changes only
  how long you wait, not the results.

The same settings can be given on the command line, which skips the questions:

```powershell
..\.venv\Scripts\python.exe testsuite\run_suite.py --trips-per-day 100000 --days 7 --city ghaziabad --speed max
..\.venv\Scripts\python.exe testsuite\run_suite.py --city "5x5 grid" --incidents-per-hour 60 --hours 6 --speed max
..\.venv\Scripts\python.exe testsuite\run_suite.py --run-id 2026-12-19_09-00-00 --add-days 3
```

With `--max-vehicles 5000` and no `--trips-per-day`, the suite plans as many
trips as it takes to fill the road to 5,000 at the busiest time.

Other options: `--seeds 11,12` (these seeds for the first days; the rest get
random ones; the same seed, map and settings give the same day again),
`--commute-share`, `--incidents-per-hour`, `--modes default,density` (run only
some), `--engine both|fear|sumo`, `--comply 0.5` (share of drivers who follow
FEAR-NCO's advice), `--hours 3` (only the first hours of the day, for a quick check),
`--keep-inputs` (keep the generated trips), `--no-open`.

The map editor can stay open during a run: the suite works on a copy of the
map taken at the start. So can the live simulation: the suite builds and runs
its own copy of the engine (`testsuite/.engine/`), rebuilt whenever the
engine's source changes.

### SUMO

SUMO is free and needs no setup beyond installing it
([eclipse.dev/sumo](https://eclipse.dev/sumo/); the suite was made with 1.28). The
suite finds it in `C:\Program Files (x86)\SUMO` or where the `SUMO_HOME`
environment variable points. Without it, only FEAR's engine can be chosen.

`sumo/sumo_net.py` turns the map into a SUMO network with the same roads, lanes,
speed limits, one-way streets and signal timetables. `sumo/sumo_run.py` drives
the day in SUMO and applies the same signal rules. What differs is the driving:

| | FEAR's engine | SUMO |
|---|---|---|
| Position on the road | Anywhere across it; small vehicles squeeze past | In lanes |
| Looking for a better route | Every 30 s | Every 3 min |
| Changing a green | Once the junction is clear | 3 s yellow, 1 s all red |
| Standoffs | Moved on after 2 to 5 min | Moved on after 5 min standing still |
| Start and end of a trip | At the place itself | At the nearest cut in the road, up to about 50 m away |

## What comes out

Each run gets its own folder, `testsuite/results/<date>_<time>/`:

| File | What it is |
|---|---|
| `results.json` | Date and time of the run, the settings, what was planned, every mode's results, and how sure the differences are. |
| `dashboard.html` | The comparison: key results, the day hour by hour, how sure the differences are, emergency response, trips by purpose and vehicle type, bottlenecks. Every chart has a table view. |
| `heatmap.html` | The map, one per mode side by side, every 15 minutes: congestion, traffic, junction queues, and the change against fixed timings. Press Play to watch the day. |
| `map_data.json` | The map the run used. |
| `<mode>/trips.csv` | One line per trip: due time, departure, arrival, distance, time crawling, stopped and at red lights. |
| `<mode>/timeseries.csv` | Every simulated minute: vehicles on the road, waiting to leave, average speed. |
| `<mode>/heat.bin`, `summary.json` | Per road and junction, per 15 minutes (layout in `summary.json`). |
| `<mode>/engine.log` | The engine's own output. |
| `sumo/` | In a run on both engines: SUMO's results, with the same files. |
| `engines.html`, `engines.json` | In a run on both engines: whether they agree. |

A run of several days has the map, `results.json` (every day's seed and
figures, the averages and the differences) and `dashboard.html` (the
comparison) in its own folder, and the rest per day in `day-001/`, `day-002/`,
and so on. Trip lists over 20 MB are stored compressed (`trips.csv.gz`).

To redraw the pages from a finished run (for example after changing a page):

```powershell
..\.venv\Scripts\python.exe testsuite\reports\analyze.py testsuite\results\<run>
..\.venv\Scripts\python.exe testsuite\reports\heatmap.py testsuite\results\<run>
..\.venv\Scripts\python.exe testsuite\reports\engines.py testsuite\results\<run>
```

(SUMO's pages: give `testsuite\results\<run>\sumo`. `engines.py` is for runs on both engines.)

For a several-day run, give these a day's folder, then run `testsuite\reports\days.py
testsuite\results\<run>` for the comparison.

## How the day is made

`backend/tools/traffic/generate_vehicles.py` plans the trips. It can also be run on its own
(`--help` lists the options).

- **How many, when: trips per day** (`--trips`). Exactly that many trips,
  emergencies on top, spread by departure time: busiest at 10:00 and 17:00,
  high at 14:00, low at 06:00 and 22:00, moderate in between (`TRIP_CURVE` in
  the script). Return journeys count towards the number.
- **How many, when: filling the road** (`--max-vehicles` without `--trips`).
  The number of vehicles on the road follows this curve, as a share of the peak:
  - nearly empty at 05:00, rising to the morning peak at 10:00;
  - easing until 12:00, up again until 14:00, down until 15:00;
  - up to the evening peak at 17:00 to 18:00, easing until 21:00, almost
    empty by 23:00.
  
  For every minute, the generator estimates how many earlier trips are still
  driving and starts enough new ones to meet the curve. The estimate uses
  typical speeds. When roads jam, trips last longer, so the simulation can
  hold more vehicles than planned until it reaches the cap.
- **Where to.** Every building counts, inside a drawn zone or not. Homes, workplaces and places for errands come from the map:
  - buildings, by estimated residents and jobs (footprint × floors): houses and apartments are homes;
    shops, offices and industry are workplaces;
  - the residential, commercial and industrial zones drawn in the editor, which make their kind of place more likely without replacing the buildings;
  - amenities such as markets, schools and hospitals.
- **Who.** Each trip belongs to a person with a vehicle and a driver
  personality, kept for all of that person's trips:
  - **commute**: 60% of morning trips (`--commute-share`) go from a home to a
    workplace. The same person drives back 4 to 11 hours later.
  - **chores**: shops, schools, clinics and visits, mostly with a return trip
    20 to 120 minutes later. Around midday some start from workplaces.
  - **goods**: trucks between industrial areas and businesses.
  - **bus**: buses between distant points on main roads.
  - **emergency**: 4 incidents an hour (`--incidents-per-hour`), half spread
    evenly over the day and half following the traffic curve. Each is
    answered from the nearest hospital, fire station or police station (police
    stations stand in for fire stations where the map has none). The vehicle
    drives to the incident and back.
- **The same seed, map and settings always give the same day.**

## How it is measured

| Measure | Meaning |
|---|---|
| Trip time | Leaving to arriving, for trips that arrived. |
| Congestion time | Time spent below 10 km/h: queues, jams, red lights. |
| Delay | Trip time beyond the time the same route takes on empty roads at the speed limit. |
| Red-light wait | Time stopped in front of a red or yellow light. |
| Wait to leave | A trip waits to start while its own road has no room, or the limit on vehicles at once is reached. |
| Vehicle-hours lost | Delay plus waiting to leave, plus congestion of trips still driving at the end. |
| Response time | From the call to the emergency vehicle reaching the incident. |
| Junction queue | Vehicle-seconds crawling within 120 m of a junction. |
| Standoffs untangled | Vehicles the engine moved on along their own route, past the next junction, because they were in a standoff nobody could leave: waiting for each other in a circle for 2 minutes, or at the head of a queue that hadn't moved for 5 minutes with no red light. Real drivers would reverse or squeeze past; a simulation needs a way out (SUMO, for instance, "teleports" such vehicles). Shown per mode under *What became of the trips*. |
| Same trips, every mode | Average trip time over only the trips that arrived in every mode: a like-for-like comparison. |

### How sure the differences are

Every mode drives the same trips and answers the same calls, so they are
compared in pairs (`reports/significance.py`):

- **Emergencies:** call by call. A call not answered by the end counts as
  waiting until then.
- **Ordinary trips:** only those that arrived in both modes. Trips that leave
  close together share the same jams, so the half hours of the day are
  compared, not single trips.
- **95% range:** where the real average difference most likely lies.
- **p:** the chance of a difference this big if the two modes were really the
  same.
- **Corrected p:** a dozen measures are compared for each pair of modes, and
  about 1 in 20 would fall below 0.05 by luck. This p allows for that (Holm's
  method). Below 0.05 the difference is marked *better* or *worse*. *Perhaps*
  means only the plain p is that low.

### Research statistics

The dashboard also gives the measures of the FEAR-NCO study and the indexes
traffic studies use, each with its 95% range where it has one:

| Measure | Meaning |
|---|---|
| Past their target | Share of calls answered later than 8, 12 or 16 minutes, by urgency. A call still waiting at the end counts once its target has passed. Its 95% range is Wilson's. |
| Time past the target | Minutes late, 0 for calls in time, averaged over all calls. |
| Response against an empty road | All response times together, divided by the time the quickest routes take on empty roads. |
| Travel time index | Trip time divided by the same route's time on empty roads. |
| Planning time index | The travel time index 95% of trips stay below. |
| Buffer index | How much more that is than the average, as a share of the average. |
| Two emergencies at one junction | How often two emergency vehicles needed the same lights from different roads at once. Only where that happens can FEAR-NCO's ordering make a difference. |

Three of the study's measures are not here: the extra delay that the emergencies
cause, the time traffic takes to recover, and the extra waiting. They need a second
simulation of every day without emergencies.

Runs from before 20 December 2026 don't record how urgent a call was, so they
show no targets. To add these statistics to an older run:

    python testsuite/reports/analyze.py testsuite/results/<run>

One simulated day is one sample of a city's traffic. For a firm conclusion,
simulate several days.

Emergency vehicles always get onto the road at once, even when the cap is
reached. Their trips are counted only in the emergency figures.

## How long it takes

There is no limit on vehicles or trips in the engine. Each mode on each engine
runs as its own process, at the same time as the others, and they share all of
the computer's cores. A SUMO run uses a little more than one core and about
400 MB. In FEAR's engine, driving, junction planning and route searches are split over
threads, so more cores make a run faster. The thread count doesn't change the
results. Days run one after another.

Measured on a 20-thread laptop (i7-13650HX), four modes on both engines at once,
eight simulations side by side:

| Vehicles on the road | FEAR's engine | SUMO |
|---:|---:|---:|
| 1,000 | 40 times real time | 26 times |
| 3,000 | 29 times | 5 to 7 times |
| 5,000 | 7 times | 3 times |
| 10,000 | 3 times | |

SUMO is the slower one: it moves its vehicles on one core, whatever the
computer has. With more than about 300,000 trips a day, run the day on FEAR's
engine alone and compare with SUMO on a smaller day or a few hours.

**Graphics cards don't help here.** Moving the vehicles, the only step a
graphics card could take over, is about a fifth of the engine's time; the rest
(who goes first at a junction, who may change lane, the routes) depends on the
order the vehicles are handled in. Measured with a GeForce RTX 3050: sending
10,000 vehicles there and back 20 times per simulated second takes as long as
the processor needs to move them, and the gain on a completely full map would be
at most 12%. Intel's built-in graphics are slower than the processor, and SUMO
has no support for either.

What limits a big day is the map. The main limit is how many vehicles its roads
can pass, see below.

At a 5,000 peak the plan asks for far more trips than Ghaziabad's roads pass,
so from about 08:00 the road stays full and the rest wait to leave; about half
the trips never start. Traffic keeps moving (15-17 km/h) rather than locking
up. Choose a lower peak for a day where most trips get through.
