# Traffic test suite

Simulates one or more days of traffic, 05:00 to 23:00. Each day runs three
times on the same map with the same trips and the same drivers. Only the
traffic signals change:

| Mode | Signals |
|---|---|
| `default` | Fixed timings. Emergency vehicles get no help. |
| `emergency` | Fixed timings, but signals turn green ahead of an emergency vehicle. |
| `density` | Timings follow the queues (the "Auto" mode), plus the same emergency priority. |

It then compares the three on trip time, congestion, delay, red-light waiting,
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
  (trips per day, most vehicles on the road, days, city, speed, hours, signal
  modes, and under *More settings* the seeds, commute share and emergencies per
  hour), with an estimate of how
  long the run will take, and **Run test**. While a run is going, the panel
  shows each mode's simulated clock, vehicles on the road and waiting, an
  estimate of the time left, the log, and **Stop this run**. Only one run at a
  time.
- **View results** lists every finished run (newest first). Choosing one opens
  its dashboard in the panel; the **Heatmap** tab shows its heatmap, and
  **Open in new tab** opens the page on its own. For a run of several days, a
  second list picks one day or all of them.
- **Add days** simulates more days for the run on view, with the same settings
  and map and new seeds, and adds them to its comparison. The earlier days are
  not run again. It also continues a run that was stopped: finished days are
  kept, only the day in progress is lost. Runs made before this feature can't
  be extended, because the engine has changed since.

The panel is served by `serve.py` (`/api/testsuite/runs`, `status`, `start`,
`add-days`, `stop`; the pages under `/testsuite-results/`). A run started there keeps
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
- **City**: one of the cities (jurisdictions) drawn in the map editor, or `all`.
- **Speed**: `1`, `2`, `4` ... times real time, or `max`. At `1` the day takes
  18 hours. Physics always runs in 0.05 s steps, so the speed changes only
  how long you wait, not the results.

The same settings can be given on the command line, which skips the questions:

```powershell
..\.venv\Scripts\python.exe testsuite\run_suite.py --trips-per-day 100000 --days 7 --city ghaziabad --speed max
..\.venv\Scripts\python.exe testsuite\run_suite.py --run-id 2026-12-19_09-00-00 --add-days 3
```

With `--max-vehicles 5000` and no `--trips-per-day`, the suite plans as many
trips as it takes to fill the road to 5,000 at the busiest time.

Other options: `--seeds 11,12` (these seeds for the first days; the rest get
random ones; the same seed, map and settings give the same day again),
`--commute-share`, `--incidents-per-hour`, `--modes default,density` (run only
some), `--hours 3` (only the first hours of the day, for a quick check),
`--keep-inputs` (keep the generated trips), `--no-open`.

The map editor can stay open during a run: the suite works on a copy of the
map taken at the start. So can the live simulation: the suite builds and runs
its own copy of the engine (`testsuite/.engine/`), rebuilt whenever the
engine's source changes.

## What comes out

Each run gets its own folder, `testsuite/results/<date>_<time>/`:

| File | What it is |
|---|---|
| `results.json` | Date and time of the run, the settings, what was planned, and every mode's results. |
| `dashboard.html` | The comparison: key results, the day hour by hour, emergency response, trips by purpose and vehicle type, bottlenecks. Every chart has a table view. |
| `heatmap.html` | The map, one per mode side by side, every 15 minutes: congestion, traffic, junction queues, and the change against fixed timings. Press Play to watch the day. |
| `map_data.json` | The map the run used. |
| `<mode>/trips.csv` | One line per trip: due time, departure, arrival, distance, time crawling, stopped and at red lights. |
| `<mode>/timeseries.csv` | Every simulated minute: vehicles on the road, waiting to leave, average speed. |
| `<mode>/heat.bin`, `summary.json` | Per road and junction, per 15 minutes (layout in `summary.json`). |
| `<mode>/engine.log` | The engine's own output. |

A run of several days has the map, `results.json` (every day's seed and
figures, the averages and the differences) and `dashboard.html` (the
comparison) in its own folder, and the rest per day in `day-001/`, `day-002/`,
and so on. Trip lists over 20 MB are stored compressed (`trips.csv.gz`).

To redraw the pages from a finished run (for example after changing a page):

```powershell
..\.venv\Scripts\python.exe testsuite\reports\analyze.py testsuite\results\<run>
..\.venv\Scripts\python.exe testsuite\reports\heatmap.py testsuite\results\<run>
```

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
| Same trips, every mode | Average trip time over only the trips that arrived in all three modes: a like-for-like comparison. |

Emergency vehicles always get onto the road at once, even when the cap is
reached. Their trips are counted only in the emergency figures.

## How long it takes

There is no limit on vehicles or trips in the engine. Each mode runs as its own
engine process, at the same time as the others, and they share all of the
computer's cores: driving, junction planning and route searches are split over
threads, so more cores make a run faster. The thread count doesn't change the
results. Days run one after another.

Measured on a 20-thread computer, all three modes together, in short tests:
5,000 vehicles on the road run at about 7 times real time, 20,000 at a little
over real time. A million-trip day takes about 750 MB per mode to load.

The first full day (5,000 peak, Ghaziabad, speed `max`) took 231 minutes with
the earlier engine, which did the driving on one thread.

What limits a big day is the map. The main limit is how many vehicles its roads
can pass, see below.

At a 5,000 peak the plan asks for far more trips than Ghaziabad's roads pass,
so from about 08:00 the road stays full and the rest wait to leave; about half
the trips never start. Traffic keeps moving (15-17 km/h) rather than locking
up. Choose a lower peak for a day where most trips get through.
