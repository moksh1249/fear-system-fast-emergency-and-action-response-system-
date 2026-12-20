# FEAR-NCO: method

Network-wide coordination of several emergency vehicles (EVs) at once.
Code: `planner.py` (the decision), `run.py` (the control loop in SUMO),
`backend/engine/traffic/nco.hpp` (the FEAR engine version, used by the test
suite).

## 1. The problem

A request is E_i = (s_i, d_i, u_i, tau_i, r_i): start, destination, urgency
class, latest acceptable arrival, vehicle. At time t every active EV has a
route p_i (a list of roads) and a green lead l_i. A **visit** (i, n) is EV i
passing junction n; it needs the green from sigma_in until its arrival a_in.

**Arrival model.** With q vehicles ahead on the approach and saturation flow s:

    c_in     = lost + l_i + q / s                        green needed before arrival
    a_in     = max(a_i,prev + drive_in * g(l_i),  release_in + lost + q / s)
    sigma_in = max(release_in, a_in - c_in)

`drive_in` uses the speed an EV can reach at the road's occupancy (it overtakes
on an empty road and crawls on a full one). `g(l)` is how much longer than
planned an EV takes with lead l, measured on tuning runs: cars still moving
ahead of it slow it down unless they were released early enough.

**Conflict graph.** Nodes are visits. Two visits at n conflict if their
movements cannot share a green and [sigma, a + lost] overlap. Resolving a
conflict means choosing a direction: i before j sets
`release_jn = a_in + lost`, and j's queue grows while it waits (the **wake**):
`q_jn += inflow * (a_in - sigma_in)`. A delay travels along the rest of j's
route and can create or remove later conflicts. This is the alternative graph
used to reschedule trains, with signalised junctions as the shared track and
with a queue that grows while it is blocked. A precedence that would go round
in a circle (i waits for j at one junction, j for i at another) has no finite
schedule and is rejected, which rules out a planned gridlock between EVs.

## 2. Objective: lexicographic, not a weighted sum

    level 1   R = sum_i w(u_i) * ( P(F_i > tau_i) + E[(F_i - tau_i)+] / 60 )
    level 2   C = sum_visits (a - sigma) * (others waiting + their debt) / 60  +  sum_i w(u_i) (F_i - t) / 10

F_i is the predicted finish, normal with standard deviation rho * (F_i - t).
Plans are compared on R (in steps of 0.02) and only then on C, so civilian
delay can break ties between plans of equal emergency risk and never buy
extra risk. The expected-lateness term keeps an EV that will miss its deadline
from being given up.

## 3. Deciding (every 5 s)

1. Observe roads, queues and EV positions; rebuild the visits.
2. **Order.** Best-first search over the first conflict in time, both ways
   (conflict-based search from multi-agent path finding), started from the
   usual "most urgent first, then nearest" order.
3. **Route and lead.** EV by EV, try up to four alternative routes and leads
   of 0, 10 or 20 s, re-resolving all conflicts each time; keep what lowers
   (R, C). Every accepted change lowers it, so this ends.
4. **Commit.** An EV within 12 s of a green it already has keeps it.
5. **Keep the route free.** Roads an EV needs within 120 s get a price; max
   pressure then stops feeding them, and drivers about to enter a crowded one
   are advised to go another way. Each follows with probability p. The
   controller does not know p: it estimates it from what drivers did and asks
   1/p as many.
6. **Recover.** Green that others were due and did not get is written to a
   ledger per approach (capped at one road's capacity) and added to the
   pressure until it has been given back, unless the road ahead is full.

**What can be said exactly.** Adding a precedence never makes any EV earlier
in this model, so R never falls down the search tree. If the search ends before
its limit of 60 nodes, the order found has the lowest R for the given routes
and leads (to the rounding step), and because it starts from the urgent-first
order it is never worse than that rule, limit or not. `test_planner.py` checks
the first claim against brute force. Neither is a claim about real traffic:
they hold for the prediction, and step 3 is a local search, not a global
optimum.

## 4. What is new and what is not

| Idea | Already published | Here |
|---|---|---|
| Conflict graph and urgency levels for several EVs | Yes: [mixed-criticality preemption](https://arxiv.org/pdf/2109.03210), per intersection, fixed routes, higher level first | Over whole routes, with delay and queues carried from junction to junction |
| Joint route and signals | Yes, one EV: [EMVLight](https://arxiv.org/pdf/2206.13441), [two-step MPC](https://arxiv.org/abs/2204.05405) | Several EVs, one objective, orders re-solved for every route tried |
| Lexicographic traffic control | Yes, without EVs: [Pham and Ahn](https://arxiv.org/html/2510.04038v1) | Deadline risk above civilian cost |
| Recovery after preemption | Yes: the MPC above has a recovery phase; others are known to us only from abstracts | A ledger of owed green, and recovery measured against the same day without emergencies |
| Order by who loses more, not by rank | Not found | Sections 1-2 |
| Green lead chosen from spare time | Learned trigger times for one EV: [MLEVP](https://arxiv.org/abs/2605.13814) | Chosen per EV from its deadline risk |
| Advice with unknown compliance, for EVs | Not found | Section 3, step 5 |

"Not found" means about 25 web searches on 19 December 2026, not a systematic
review. These could not be opened and must be read before any novelty claim
is submitted: *Timely and Non-Disruptive Response of Emergency Vehicles* (RTNS
2021), *Multiple Emergency Vehicle Priority in a Connected Vehicle
Environment* (2023), *EMGLight* (SAE 2025-01-7124), Chen et al. (IET ITS 2024),
*TrafCopAgent* (Sci Rep 2026).
