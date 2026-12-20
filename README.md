# FEAR - Fast Emergency and Action Response

FEAR gets help to emergencies faster, without bringing the rest of the city to a halt. It connects four groups that usually work apart: the people who need help, the control room, the crews on the road, and the traffic lights.

**Contents**

- **Understand it:** [The objective](#the-objective) · [What FEAR does](#what-fear-does) · [How it works](#how-it-works) · [Roles and who sees what](#roles-and-who-sees-what) · [What is real and what is simulated](#what-is-real-and-what-is-simulated)
- **Test it:** [The traffic test suite](#the-traffic-test-suite) · [The research: FEAR-NCO](#the-research-fear-nco)
- **Run it:**
  1. [Starting and stopping FEAR](#1-starting-and-stopping-fear)
  2. [Other computers: FEAR Command in a browser](#2-other-computers-fear-command-in-a-browser)
  3. [Phones: installing the Android apps](#3-phones-installing-the-android-apps)
  4. [Setting FEAR up on a new computer](#4-setting-fear-up-on-a-new-computer)
  5. [The internet address](#5-the-internet-address)
  6. [When something goes wrong](#6-when-something-goes-wrong)
  7. [For developers](#7-for-developers)

**In a hurry?** On a computer where FEAR is set up, double-click **Start FEAR**. On a new one, double-click **Set up FEAR (first time).bat** first.

---

## The objective

When someone needs an ambulance, a fire engine or the police, time is lost in four places:

| Where time is lost | What FEAR does about it |
|---|---|
| **Reporting.** The caller is frightened, may not speak the operator's language, and can't say exactly where they are. | One tap sends an SOS with the location. A voice responder asks short questions in the caller's own language. |
| **Deciding.** Someone has to judge how serious it is, what to send, and which vehicle is nearest. | Every report is rated automatically, with the help it needs and the nearest free units by road time. If nobody reacts for 2 minutes, an AI agent can send them. |
| **Driving.** The vehicle stands in the same queues and at the same red lights as everyone else. | Traffic lights turn green ahead of it, and it gets turn-by-turn directions. |
| **Everyone else.** Clearing the way for one vehicle can jam the roads for thousands. | Signals follow the real queues, and every way of giving priority is measured on both: how fast help arrives, and what it costs other traffic. |

The project also asks a research question: **what should the lights do when several emergencies happen at once and need the same junctions?** The answer it proposes is [FEAR-NCO](#the-research-fear-nco).

The map in this copy is **Ghaziabad, India**. Other areas can be added from OpenStreetMap.

---

## What FEAR does

| Part | Who uses it | Where |
|---|---|---|
| **FEAR server + GUI**: live map, traffic simulation, map editor, FEAR Command panel, traffic test suite | The control room, on the server computer | Desktop icon **Start FEAR** |
| **FEAR Command** web dashboard | Admins and control-room staff on other computers | `https://app.fearsystem.me/command/` |
| **FEAR** Android app | Citizens | `https://app.fearsystem.me/get` |
| **FEAR Command** Android app | Emergency and government drivers; staff on a tablet | `https://app.fearsystem.me/get` |

**One computer runs FEAR.** Everyone else connects to it.

**Citizens** can send an SOS, report a problem by voice or form, follow what happens to it, get directions with live traffic, and manage their own vehicles and account.

**The control room** sees every incident, unit and traffic light on one live map. It verifies reports, dispatches and recalls units, sends alerts, manages staff and vehicles, and can check every action in the audit log.

**Drivers** get the task, the route and spoken directions on their phone. Their position is sent while they are on duty, and the lights on their route turn green.

---

## How it works

### One emergency, from start to finish

```mermaid
flowchart TD
    A[Citizen taps SOS or Report] --> B{Talk or fill in a form}
    B -->|Talk| C[AI responder asks up to 6 short questions<br/>in the caller's language]
    B -->|Form| D[Type, or speak and check the text]
    C --> E[Triage: severity 1 to 5, people hurt, what is needed]
    D --> E
    E --> F[Incident on every control-room screen]
    F --> G{Someone in Command reacts?}
    G -->|Yes| H[Dispatch the nearest free units]
    G -->|Not within 2 minutes| I[AI dispatch agent sends them,<br/>within fixed limits]
    H --> J[Driver accepts on the phone]
    I --> J
    J --> K[Route is planned, lights turn green ahead]
    K --> L[Arrival, then back to base]
    K --> M[Position, route and lights<br/>live on the map]
```

1. **Report.** The app sends the location with the SOS. In a voice report the responder asks what happened, who is hurt, and whether the caller is safe. An SOS goes out after the first answer; it never waits for the rest.
2. **Triage.** Fixed rules look for key terms ("not breathing", "trapped") and set a minimum severity. An AI model adds a summary and can raise the rating, but can't lower it below the rules.
3. **Dispatch.** Command sees the recommended units and sends them. If nobody reacts for 2 minutes, the AI dispatch agent acts. It is limited in number, distance and kind of incident, every decision is explained and logged, and Command can recall any unit. It can be set to **Auto**, **Advise** (recommend only) or **Off**.
4. **The way there.** The route planner finds the fastest route. The traffic engine follows the vehicle and turns each signal on its route green about 10 seconds before it arrives.

### The parts and how they talk

```mermaid
flowchart LR
    subgraph Phones and browsers
        P1[FEAR app]
        P2[FEAR Command app]
        P3[Command dashboard]
    end
    subgraph Server computer
        G[GUI server<br/>serve.py, port 8765]
        B[Backend<br/>FastAPI, port 8080]
        D[(Database<br/>SQLite)]
        E[Traffic engine<br/>C++, port 8766]
        R[Route planner<br/>C++]
        M[(Map<br/>map_data.json)]
        T[Test suite<br/>FEAR engine and SUMO]
    end
    P1 & P2 & P3 <-->|Wi-Fi or internet link| B
    G --> B
    G --> T
    B <--> D
    B <-->|positions, signals| E
    B --> R
    E --> R
    M --> E & R & T
    B <-->|speech, triage| AI[Sarvam AI]
```

| Part | What it does | Made with |
|---|---|---|
| **GUI server** (`serve.py`) | Serves the simulation page and the map editor to the server computer only. Starts and stops everything else. | Python |
| **Backend** (`fear_backend`) | Accounts, incidents, dispatch, live positions, places and directions, the internet link. The apps and dashboards talk to this. | Python, FastAPI, SQLite |
| **Traffic engine** (`sim_engine`) | Moves every vehicle and switches every traffic light, 20 times a simulated second. | C++17 |
| **Route planner** (`ch_*`) | Finds fastest routes over the whole map in well under a second, with contraction hierarchies: shortcuts worked out once per map. | C++17 |
| **Phone apps** | FEAR, FEAR Command and the web dashboard, with shared code for the map, location and navigation. | Flutter |
| **Voice and AI** | Speech to text, spoken questions, and help with triage and dispatch. Without a key, voice is off and the rules work alone. | Sarvam AI |

### Two ways to run the live map

A switch at the top of the sidebar chooses where the vehicles come from:

- **Simulation:** made-up traffic from a planned day. For trying things out and for demonstrations.
- **Realistic:** only real phones move: drivers on duty, and FEAR app users who share their position anonymously.

### Traffic lights

Only one approach to a junction is green at a time, and the next one starts only when the junction is clear. There are five ways to run them:

| Mode | What the lights do | Live map | Test suite |
|---|---|---|---|
| **Fixed timings** | Every approach gets its set time, in turn. | Yes | Yes |
| **Fixed + emergency priority** | The same, but the approach of an emergency vehicle turns green about 10 seconds before it arrives. | Yes | Yes |
| **Adaptive + emergency priority** (Auto) | The approach with the biggest queue goes next, for 6 to 30 seconds. Emergency priority as above. | Yes | Yes |
| **FEAR-NCO** | As adaptive, but emergencies that need the same junctions are planned together, and drivers are asked to keep off their roads. | No, it is still research | Yes |
| **FEAR-NCO full planner** | As FEAR-NCO, but the routes and the order at every light are settled for all emergency vehicles together. | No, it is still research | Yes |

### The traffic itself

Each simulated vehicle is a driver with a personality: cautious or pushy, which decides speed, gaps and overtaking. Vehicles keep their real size, look ahead, give way, change lanes, overtake through oncoming gaps and filter past queues. Every 30 seconds they check whether another way has become clearly faster.

A day of traffic is planned from the map: people live in its houses, work in its offices and factories, go shopping and drive home again. Goods vehicles, buses and emergencies are added. It is busiest at 10:00 and 17:00.

### The map

The map comes from OpenStreetMap: roads, lanes, one-way streets, buildings, hospitals, stations and traffic signals. The **map editor** changes any of it: roads, signals and their timings, buildings, residential, commercial and industrial zones, and the areas each authority is responsible for. A new area is added by uploading an `.osm` file under **FEAR Command → Map**.

**Adding areas and cities.** Export the new area from OpenStreetMap with a small overlap, and upload it. Roads that are already on the map stay as they are, with your edits, even if OpenStreetMap has renumbered or split them since. New roads are joined to them at the junction they share, or at a new one. Roads you deleted stay deleted. The import log says how many places were joined.

- An area that doesn't touch the old one works too, but no trip can go from one to the other until the roads between them are imported.
- To test a new city by itself, draw its jurisdiction in the map editor. It then appears in the test suite's list of cities.
- Everything within 150 km of the first area can be on one map. A trial with 16 times today's roads (77,500) worked: 12 seconds to prepare the routes, 70 seconds to convert it for SUMO. The same traffic took FEAR's engine two to three times as long.

---

## Roles and who sees what

```mermaid
flowchart TD
    SA[Super admin<br/>runs the platform] --> CS[Command seats]
    SA --> OA[Organization admins<br/>health, fire, police, transport...]
    OA --> OB[Admins of the organizations below<br/>hospitals, stations]
    OA --> DR[Drivers and vehicles]
    OB --> DR
    CS -->|dispatch| DR
    CI[Citizens] -->|SOS and reports| CS
    DR -->|help| CI
```

| Role | Can do |
|---|---|
| **Citizen** | Send an SOS, report problems, get directions, manage their own account and vehicles. |
| **Driver** | Accept tasks, navigate, share position while on duty, through the vehicle they are assigned to. |
| **Organization admin** | Manage the drivers and vehicles of their own organization, and the organizations below it. |
| **Command seat** | Work with live incidents, as far as their authority goes (next table). |
| **Super admin** | Make accounts and organizations, add map areas, read the audit log. |

| Command seat | Sees incidents about | Dispatches |
|---|---|---|
| **ICCC** (integrated control centre) | Everything | Ambulances, fire engines, police |
| **Health Command** | Medical emergencies, accidents | Ambulances |
| **Fire Command** | Fires, accidents, hazards | Fire engines |
| **Police Command** | Crime, accidents, hazards, blocked roads, congestion | Police |
| **City Traffic** | Everything; also controls signals, like ICCC | - |
| **Municipal** | Hazards, blocked roads, congestion | - |
| **RTO** | None: checks vehicle registrations | - |
| **Analytics** | None: totals only | - |

**Privacy:**

- A caller's number is visible only to the authority handling that incident, only while it is open, and every look is logged.
- Command works with vehicles, not with drivers' names. Opening a driver's identity needs a reason and is logged.
- Citizens' positions are not stored. Shared traffic positions carry a tag that changes every 10 minutes.
- Removing a person erases their name, number, address and licence.

`apps/README.md` describes every feature in detail: the voice responder, triage rules, the AI agent's limits, navigation, QR sign-in and more.

---

## What is real and what is simulated

FEAR is a working prototype, not yet a certified emergency service.

| In a real city | In this project |
|---|---|
| Traffic light controllers at the junctions | The traffic engine's simulated lights. No real light is switched. |
| Traffic | Simulated, or the phones of people using the app. There are no measured traffic counts for Ghaziabad behind it. |
| One-time codes by SMS | Shown to the admin in FEAR Command, who passes them on. |
| Vehicle checks with the RTO (VAHAN) | Checked by hand by an RTO account. |
| Servers that are always on | One computer, reachable at `https://app.fearsystem.me` while it is on. |

---

## Watching one simulated day

The **Simulation** section in the simulation page's sidebar plays one day of traffic on the map, with the same settings as one run of the test suite:

1. Set the **trips per day**, the **hours of the day** (05:00 to 23:00) and the **city**. *More settings* has the seed, the most vehicles on the road, the commute share, emergencies per hour, and the share of drivers who follow FEAR-NCO's advice.
2. Choose the **signal mode**: fixed timings, fixed + emergency priority, adaptive + emergency priority, FEAR-NCO, or its full planner. You can switch it while the day runs.
3. Choose the **speed**. This is how fast the engine works the traffic out, not how the map is drawn. If the computer can't keep up, the sidebar shows the speed it reaches.
4. Press **Start**. For a day that starts later than 05:00, FEAR first fills the roads with 15 minutes of traffic.

Close up, cars, motorcycles, buses, trucks, ambulances, fire engines and police cars look like what they are. **Emergency Control** sends emergency vehicles to an incident, from the nearest station if none is free on the road. **Trace path** there shows a vehicle's way in neon green.

---

## The traffic test suite

The test suite answers "is this way of running the lights really better?" It simulates one or more whole days, 05:00 to 23:00. Every signal mode gets exactly the same trips, drivers and emergencies, so only the lights differ.

**It runs on two engines:** FEAR's own and [SUMO](https://eclipse.dev/sumo/), the open-source simulator many traffic studies use. They drive differently, so a result that shows up on both doesn't depend on one simulator's way of driving. You can also choose just one.

**To run it:**

1. Open the simulation page and choose **Traffic Test Suite → Open test suite** in the sidebar.
2. Set the trips per day, days, **area** (the whole map, a city, or the 5×5 grid), **engine** (both, FEAR or SUMO) and signal modes. The defaults are fine for a first run.
3. Press **Run test**. The panel shows the progress and an estimate of the time left. The run continues if you close the browser.
4. Press **Live view** beside a simulation to watch its vehicles and lights on the map, in a new tab.
5. Press **Stop and show the results so far** if you don't want to wait for the end.

Or from PowerShell:

```powershell
cd "traffic light revamped"
..\.venv\Scripts\python.exe testsuite\run_suite.py --trips-per-day 100000 --city ghaziabad --speed max
```

Add `--engine fear` or `--engine sumo` for one engine, `--days 7` for a week, or `--hours 1` for a quick check.

**What you get,** under **View results** and in `traffic light revamped/testsuite/results/`:

- a **dashboard**: trip times, congestion, waiting at red, emergency response, the day hour by hour, the worst bottlenecks, research statistics (emergencies past their target, travel time indexes), and how sure each difference is (95% range and p-value, from the same trips and calls in both modes);
- a **heatmap** of the city that plays through the day, for each mode side by side;
- **both engines compared**: do they agree on the traffic, and on which mode is better?
- for several days, a page that averages them and shows how much days differ.

SUMO is optional. Without it, the suite uses FEAR's engine. To add it, install SUMO from [eclipse.dev/sumo](https://eclipse.dev/sumo/) and start FEAR again. Everything else is in `traffic light revamped/testsuite/README.md`.

---

## The research: FEAR-NCO

**FEAR-NCO** (Network-wide Coordinated Optimization) plans the routes and the lights of several emergency vehicles together. Every 5 seconds it decides:

- **who goes first** where two vehicles need the same junction, over their whole routes and not junction by junction;
- **which way** each vehicle takes, and **how early** each light turns green for it;
- **which drivers to ask** to take another way. It is advice: each driver decides, and FEAR-NCO estimates how many do;
- **what to give back**: approaches that lost their green get it later.

Being on time always comes first. Other traffic only decides between plans that are equally good for the emergencies.

That is the full planner. There is also a lighter version, which decides who goes first junction by junction and lets each vehicle look for its own best route. The test suite has both as signal modes, on the whole map, a city, or a 5×5 grid like the study's. The table below is the full planner in the study; the Ghaziabad results are the lighter version. [The differences](traffic%20light%20revamped/testsuite/research/fear_nco/README.md#two-versions-of-fear-nco) are listed with the study.

**What the study found** (all simulated):

| 10 emergencies at once, SUMO, normal traffic, 20 runs | Calls that arrive late | Delay per car |
|---|---|---|
| Fixed timings, no priority | 78% | 109 s |
| Adaptive lights, no priority | 90% | 101 s |
| Nearest vehicle first (usual rule) | 18.5% | 114 s |
| Most urgent vehicle first (usual rule) | 15.5% | 116 s |
| **FEAR-NCO** | **15.5%** | **107 s** |

- **As punctual as the best simple rule, with about half the extra delay for everyone else** (7.5 s per car instead of 15 to 16). Heavy traffic gives the same picture.
- **On the Ghaziabad map**, over three simulated rush hours with 60 emergencies an hour, adaptive lights made other people's trips about a quarter shorter than fixed timings, with or without FEAR-NCO. Average response times were between 5.1 and 5.5 minutes in every mode, and the differences are within chance.
- **So for this map today, adaptive lights are the clear improvement.** FEAR-NCO pays off where many junctions with lights are needed by several emergencies at once; on the real map that advantage is not proven yet.

To see all results, press **Research results** in the test suite section of the sidebar. The code, the method and how to repeat the study are in `traffic light revamped/testsuite/research/`.

---

## 1. Starting and stopping FEAR

This is done on the **server computer**, the one that has this folder. If FEAR has never run on that computer, do [section 4](#4-setting-fear-up-on-a-new-computer) first.

### Start

Double-click **Start FEAR** on the desktop. You can also use **Start FEAR.bat** in this folder, or the **FEAR** folder in the Start menu.

1. A small window opens and starts FEAR in the background. This usually takes about 10 seconds. After a map change it can take a minute.
2. When FEAR is ready, the GUI opens in your browser (`http://127.0.0.1:8765/simulation.html`). The window then lists the addresses other people need:
   ```
   On this computer:              http://127.0.0.1:8765/simulation.html
   Other computers (any network): https://app.fearsystem.me/command/
   Other computers (same Wi-Fi):  http://<this computer's Wi-Fi address>:8080/command/
   Phones - get the apps:         https://app.fearsystem.me/get
   ```
3. You can close that window. FEAR keeps running.

If FEAR is already running, **Start FEAR** just opens the GUI again.

### Sign in

In the GUI, the **FEAR Command** panel is at the top of the sidebar. Sign in there with a FEAR Command account.

- **Super admin:** the account `fear-admin`.
- **Demo accounts:** listed in `apps/DEMO_CREDENTIALS.md`. Keep that file private.

### Stop

Double-click **Stop FEAR**, or press **Close server** in the GUI.

Stopping or restarting FEAR signs nobody out. While FEAR is off, phones and other computers show "Connecting to FEAR..." and reconnect on their own once it's running again.

### Keep the server computer awake

Phones and other computers reach FEAR through the server computer. While FEAR is in use, that computer must stay **on, awake and online**.

To stop it sleeping, open **Settings → System → Power**. Under **Screen, sleep & hibernate timeouts**, set sleep to **Never** for "When plugged in".

### The start and stop files

| File | What it does |
|---|---|
| `Start FEAR.bat` | Starts FEAR in the background and opens the GUI when it's ready. |
| `Stop FEAR.bat` | Stops FEAR, including the internet link and the traffic engine. |
| `Set up FEAR (first time).bat` | Installs what FEAR needs on a new computer and makes the desktop icons. |
| `Android apps/` | The two phone apps (`.apk`) and **Install on phone (USB).bat**. |
| `For other computers/` | Browser shortcuts to copy onto other computers. |
| `launcher/` | The script behind all of these (`fear.ps1`), the icons, **Make shortcuts.bat** and **Build phone apps.bat**. |
| `logs/server.log` | What FEAR printed since its last start. The backend's own log is `traffic light revamped/backend/fear_backend/data/fear_backend.log`. |

---

## 2. Other computers: FEAR Command in a browser

Other admins **don't install anything and don't start a server**. The server computer already serves the Command dashboard to any browser. Everyone shares one live system: the same map, incidents, units and traffic lights. A change made on one computer shows up on all the others within a second.

> **Never run Start FEAR on a second computer.** That makes a separate FEAR with its own empty accounts, incidents and map. Your phones and admins wouldn't see it.

### Open it

1. On the other computer, open **Chrome** or **Edge** and go to:
   - **Any network:** **`https://app.fearsystem.me/command/`**
   - **Same Wi-Fi as the server computer:** `http://<server's Wi-Fi address>:8080/command/`. The Wi-Fi address is shown in the **Start FEAR** window and in the GUI under **FEAR Command → Network**.
2. Sign in with **your own** FEAR Command account. Each person should have their own account, because every action is recorded under the name that made it.

### Make it an app icon on that computer

Pick one:

- **Edge:** **⋯ → Apps → Install this site as an app**
- **Chrome:** **⋮ → Cast, save and share → Install page as app**
- Copy **`For other computers/FEAR Command.url`** from this folder onto that computer's desktop.

### Accounts for other admins

Make accounts in FEAR Command under **Registry → Accounts**:

- **Super admin (`fear-admin`):** can make **Command seats** (control-room desks such as ICCC, Health 108, Fire 101 and Police 112) and **Organization admins**.
- **Organization admin:** can make admins for the organizations below their own.

The new password is shown **once**; give it to the person. The 🔑 button on an account makes a new password.

### What other computers can and can't do

- **The same things as the server computer:** the dashboard has the live map, incidents, dispatch, units, signals, alerts, registry, verification, analytics and the audit log. Each account sees what its role allows.
- **Only on the server computer:** the traffic simulation GUI and the map editor (`127.0.0.1:8765`).
- **The server computer must be on, with FEAR running.**
- **Same-Wi-Fi addresses can be blocked:** some office and campus Wi-Fi blocks computers from reaching each other. Use the `https://app.fearsystem.me` address there.

---

## 3. Phones: installing the Android apps

| App | For | File |
|---|---|---|
| **FEAR** | Everyone: SOS, voice or text incident reports, directions, live traffic | `Android apps/FEAR.apk` |
| **FEAR Command** | Emergency and government drivers; Command staff on a tablet | `Android apps/FEAR Command.apk` |

The apps are for Android only and aren't on the Play Store yet, so they install from a file. Pick whichever option suits you.

### Option A - The download page (easiest)

1. On the phone, open **`https://app.fearsystem.me/get`** in the browser.
   - **From a computer instead:** open the same page there. It shows a QR code: point the phone's camera at it and tap the link. The GUI links to this page under **FEAR Command → Network → Phone apps**.
2. Tap **Download FEAR** or **Download FEAR Command**. Each file is about 70 MB, so Wi-Fi is best.
3. Open the downloaded file (from the notification, or **Files → Downloads**) and tap **Install**.
   - **"For your security, your phone is not allowed to install unknown apps from this source":** tap **Settings**, turn on **Allow from this source**, go back and tap **Install**.
   - **Play Protect "Unsafe app blocked" or "unrecognised app" warning:** tap **More details → Install anyway**.

### Option B - Send the file

Send `FEAR.apk` or `FEAR Command.apk` from the `Android apps` folder to the phone in any of these ways:

- a USB cable in "File transfer" mode;
- WhatsApp or Telegram, sent as a *document*;
- Google Drive or email.

Then tap the file on the phone and install it as in Option A, step 3.

### Option C - USB cable, straight from the server computer

Double-click **`Android apps/Install on phone (USB).bat`** and follow the steps it shows. It's also in the Start menu under **FEAR**.

- **The computer needs** the Android SDK's `adb` tool (installed with Android Studio).
- **The phone needs USB debugging on.** To turn it on: **Settings → About phone** → tap **Build number** 7 times. Then **Settings → System → Developer options → USB debugging**.

### After installing

1. **Open the app.** It finds the FEAR server by itself, on Wi-Fi or mobile data. The server address is built into the app.
2. **Allow location when asked.** "While using the app" is enough. On duty, the FEAR Command app keeps sending the driver's position with the screen off and shows a notification while it does. Also allow the microphone, which voice reports need, and notifications.
3. **Sign in:**
   - **FEAR (citizens):** mobile number and password.
     - **New users:** tap **Use a one-time code** to sign up.
     - **The code isn't sent by SMS yet.** It appears in FEAR Command under **Dev OTP outbox** (signed in as `fear-admin`), so an admin has to pass it on.
     - **Afterwards:** people can set a password under **Me**.
   - **FEAR Command (drivers):** the username and password their organization gave them. To make a driver:
     - **Registry → Drivers** in FEAR Command (organization admins);
     - or, in the GUI, **FEAR Command → Phones → Government**. This makes the vehicle, the driver and the sign-in in one step.
   - **Or with a QR code:** an admin makes a sign-in QR in the GUI under **FEAR Command → Phones**, and the person taps **Scan QR code** in the app. QR codes are optional; typing the username and password works everywhere.

**Updating an app:** download it again and install over the old one. Nobody is signed out.

---

## 4. Setting FEAR up on a new computer

Do this when FEAR runs on a computer for the first time, or moves to another one. It needs Windows 10 or 11. **FEAR runs on one computer at a time.**

1. **If FEAR already runs somewhere else, stop it there.** Copy this whole folder to the new computer. Everything is in it:
   - the database: accounts, incidents and vehicles, in `traffic light revamped/backend/fear_backend/data/fear.db`;
   - the map, the apps and the traffic engine.
2. On the new computer, double-click **`Set up FEAR (first time).bat`**. It:
   - installs Python 3.13 if the computer has no Python 3.10 or newer (it asks first);
   - creates FEAR's Python environment (`.venv`) and installs the packages in `requirements.txt`;
   - checks that the traffic engine, route planner and internet-link tool are there;
   - makes the **Start FEAR** and **Stop FEAR** desktop icons and a **FEAR** Start menu folder.
3. Start FEAR. When Windows asks whether Python may use networks, click **Allow**. Without that, computers and phones on the same Wi-Fi can't connect, although the internet address still works.
4. Move the internet address, as described in [section 5](#5-the-internet-address).

The voice features (speech to text and the AI responder) use a Sarvam AI key. It's stored in `traffic light revamped/backend/fear_backend/data/local_secrets.json`, which travels with the folder. Keep that file private.

---

## 5. The internet address

`https://app.fearsystem.me` is FEAR's permanent address. It reaches the server computer from any network, using a Cloudflare Tunnel on the `fearsystem.me` domain.

**It stays the same:**
- after restarts;
- when the server computer changes Wi-Fi;
- when its own IP address changes.

That's why the apps have it built in and QR codes are optional.

- It's up whenever FEAR is running. Start FEAR connects it, and Stop FEAR disconnects it.
- It's tied to the tunnel's key, which is stored on the server computer in `C:\Users\<you>\.cloudflared\`. Treat that folder like a password.
- **To move it to a new server computer:**
  1. Copy the `.cloudflared` folder from the old computer's user folder to the new one's.
  2. Run this once in PowerShell on the new computer:
     ```powershell
     cd "<FEAR folder>\traffic light revamped\backend"
     ..\..\.venv\Scripts\python.exe tools\setup\setup_permanent_link.py app.fearsystem.me
     ```
  3. Restart FEAR. The address then points at the new computer.
  4. Don't run FEAR on the old computer anymore. Two computers on one address would split the users between two different FEARs.
- **To set it up from scratch** (for example for another domain): the domain must be on a Cloudflare account. Run the same command with the new address; it opens a browser once to sign in to Cloudflare. To use a different address in the apps, rebuild them with `--dart-define=FEAR_SERVER=https://<address>`.
- **Without an internet address:** if the key is missing, the server falls back to a temporary `trycloudflare.com` link. **FEAR Command → Network → Go public** in the GUI does the same. Phones then need a fresh QR code to find it, and devices on the same Wi-Fi can still use the Wi-Fi address.

---

## 6. When something goes wrong

| What you see | What to do |
|---|---|
| **Start FEAR** says FEAR isn't set up | Double-click **Set up FEAR (first time)**, then start FEAR again. |
| **Start FEAR** says FEAR didn't start | It shows the last lines of `logs/server.log`. "Address already in use" means another program has port 8765 or 8080: restart the computer and try again. |
| Phones or other computers say "Connecting to FEAR..." | FEAR is off, or the server computer is asleep or offline. Start FEAR; they reconnect by themselves. |
| `https://app.fearsystem.me` doesn't open | Check that FEAR is running and the server computer is online. On the server computer, the GUI at `http://127.0.0.1:8765/simulation.html` always works. |
| Another computer on the same Wi-Fi can't open `http://<address>:8080/command/` | The Wi-Fi blocks devices from reaching each other, or Windows Firewall on the server computer is blocking Python. Use `https://app.fearsystem.me/command/` instead. |
| The test suite offers only FEAR's engine | SUMO isn't installed on the server computer. Install it from [eclipse.dev/sumo](https://eclipse.dev/sumo/), then start FEAR again. |
| The test suite shows an error after FEAR was updated | The server was started before the update. Press **Stop FEAR**, then **Start FEAR**. |
| The phone says "App not installed" | An older copy of the app was built on a different computer. Uninstall it, then install again. Also check the phone has about 200 MB free. |
| A new user didn't get their one-time code | Codes aren't sent by SMS yet. An admin finds the code in FEAR Command under **Dev OTP outbox** (signed in as `fear-admin`). |
| Someone forgot their password | **Staff and drivers:** an admin presses 🔑 on their account under **Registry**. **Citizens:** sign in with a one-time code, then set a new password under **Me**. |
| A driver's position doesn't show on the map | The app needs location permission and its notifications must be allowed. The driver must be **on duty** and within 75 m of a mapped road. |

---

## 7. For developers

```
FEAR System/
├─ Start FEAR.bat / Stop FEAR.bat / Set up FEAR (first time).bat
├─ launcher/                fear.ps1 (start, stop, setup, shortcuts, phone, build) + icons
├─ Android apps/            the release APKs, served at /get
├─ For other computers/     browser shortcuts
├─ requirements.txt         the server's Python packages
├─ tools/cloudflared/       the internet link (Cloudflare Tunnel client)
├─ apps/                    Flutter: fear_public (FEAR), fear_gov (FEAR Command app + web dashboard), fear_core (shared)
└─ traffic light revamped/
   ├─ serve.py              GUI server (port 8765, this computer only); starts the backend and the traffic engine
   ├─ docs/                 IMPLEMENTATION_STATUS.md
   ├─ front-end/            the GUI's pages (simulation.html, editor.html, index.html) and the live map_data.json
   │  ├─ js/core/           map drawing, settings, traffic lights: used by every page
   │  ├─ js/areas/          zones and jurisdictions
   │  ├─ js/editor/         the map editor, map import, route test
   │  ├─ js/simulation/     the simulation page, FEAR Command panel, test suite panel, phone view
   │  ├─ css/               style sheets
   │  └─ tests/
   ├─ maps/
   │  ├─ sources/           the OpenStreetMap and SUMO files the map was made from
   │  ├─ imports/           areas imported later
   │  ├─ routing/           the route index, built from the map
   │  ├─ vehicles/          a day's planned traffic
   │  └─ backups/           earlier copies of map_data.json
   ├─ testsuite/            simulated days under every signal mode, on two engines, compared (see its README)
   │  ├─ sumo/              the map and the signal rules for SUMO
   │  ├─ reports/           the analysis, significance, dashboard, heatmap and engine comparison
   │  ├─ research/          the FEAR-NCO study: code, results and the Research results page
   │  └─ results/           finished runs
   └─ backend/
      ├─ fear_backend/      FastAPI backend (port 8080), started from main.py
      │  ├─ core/           settings, database, table layout, passwords
      │  ├─ accounts/       sign-in, roles, staff, demo data
      │  ├─ api/            the web addresses the apps and the control room call
      │  ├─ emergency/      emergencies, triage, AI dispatch, voice responder
      │  ├─ maps/           coordinates, places, routes, directions, traffic-light lamps
      │  ├─ streaming/      live positions: the traffic engine link and the live sockets
      │  ├─ network/        finding the server, the internet link, app downloads
      │  └─ data/           this computer's own files: database, keys, internet link, log. Keep private.
      ├─ engine/            C++
      │  ├─ traffic/        traffic engine (sim_engine.exe, WebSocket on 8766)
      │  ├─ routes/         route planner (contraction hierarchies)
      │  └─ common/         JSON reader both use
      └─ tools/             run by hand, or by the backend when needed
         ├─ maps/           building, importing and repairing the map
         ├─ traffic/        planning a day's vehicles; controlling signals from another program
         └─ setup/          the permanent internet address
```

- **Run it by hand** (shows the console output):
  ```powershell
  cd "traffic light revamped"
  ..\.venv\Scripts\python.exe serve.py
  ```
  - `serve.py` opens the map editor.
  - Set `FEAR_OPEN_BROWSER=0` to stop it opening a browser.
  - Fresh demo data, with FEAR stopped: `..\.venv\Scripts\python.exe -m backend.fear_backend.accounts.seed_demo --reset`. This writes new logins to `apps/DEMO_CREDENTIALS.md`.
- **Rebuild the apps:**
  - **`launcher/Build phone apps.bat`** builds both APKs and the web dashboard, then copies the APKs into `Android apps/`. It needs Flutter on `PATH` or in `C:\flutter\flutter`.
  - The commands it runs:
    - `flutter build apk --release` in `apps/fear_public` and in `apps/fear_gov`;
    - `flutter build web --release --base-href /command/` in `apps/fear_gov`.
- **Signing:** release APKs are signed with this computer's debug key (`%USERPROFILE%\.android\debug.keystore`). An APK built on another computer won't install over one built here, so keep that file if the build moves. A real release key is needed before publishing to the Play Store.
- **The C++ engine** is rebuilt automatically when its source is newer than the `.exe`. That needs `g++` from MSYS2 UCRT64 on `PATH`. The `.exe` files in the folder are prebuilt and static, so a normal server computer doesn't need `g++`.
- **More documentation:**
  - `apps/README.md` covers features, roles and permissions, the AI dispatch agent, the voice responder, signals and phones in detail;
  - `traffic light revamped/testsuite/README.md`: the test suite, how a day is made and how everything is measured;
  - `traffic light revamped/testsuite/research/fear_nco/`: the research, its method and how to repeat it;
  - `traffic light revamped/docs/IMPLEMENTATION_STATUS.md`;
  - `CLAUDE.md` and `graphify-out/` hold the code knowledge graph.
