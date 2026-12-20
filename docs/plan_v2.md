**SightBound: Planning Time-Sensitive Evidence Checks for LLM Drone Agents**

Research and implementation plan v2 (replaces v1 "LookFirst"). Md Anas Biswas, School of Computing, University of Portsmouth. 20 December 2026. Changes from v1 follow the external technical review; the triage is in Section 14.

# 1. Summary

**Problem.** LLM agents fly PX4 and ArduPilot drones by calling tools, and they plan from site facts: notes from staff, operator briefings and memory of earlier flights. A fact can be wrong because someone planted it, or right when written and wrong by the time it is used. A pad that was clear when the drone looked can be occupied when it lands.

**Idea.** Treat every check as a time-limited permission. Before a landing, descent or low pass, the drone needs evidence that covers the space the manoeuvre uses and stays valid until the manoeuvre ends. A planner decides which checks to buy, where to look from and when, and reuses one check for several tasks only while it still covers them. Each check is charged for two risks: the sensor missing a hazard, and the site changing before use. A mission ledger keeps the total charge under α. A gate outside the LLM is the only way any movement reaches the flight controller.

**Contributions.**

- Time-limited evidence for drone actions: each check has a footprint and a validity window, and an action may only use it inside that window.

- An evidence planner that chooses when and where to check, reuses valid checks across tasks, and swaps or refuses tasks when the budget does not cover them (exact CP-SAT version on small sites, greedy version at scale).

- A guarantee: the chance that any executed manoeuvre relies on a predicate that is false at some moment of its use is at most α, whichever facts the attacker planted, under stated assumptions on sensing and change rates.

- A reserve rule checked at every reachable point, so planted notes can cost tasks but never the return reserve.

**The decisive experiment.** Two planners with the same gate, viewpoints, sensors, travel times, reserves and budgets: one checks each premise locally just before use; the other schedules checks across tasks. The paper stands on whether joint, time-aware scheduling completes more useful work at the same risk and energy, and how that changes with how fast the site changes.

**Evidence.** Tier 1 synthetic sites (main results, CPU). Tier 2 PX4 SIH with Qwen2.5-7B on vLLM (integration). Optional image study. No paid API.

# 2. Motivation

On 1 October 2025 two Amazon MK30 delivery drones hit a crane boom in Tolleson, Arizona (NTSB WPR26LA001, N579PA, 09:49, and WPR26LA002, N791PA, 09:58) \[17\]. The preliminary findings put the morning rooftop scan at about 06:58 and the crane's erection between 07:30 and 08:00, with impacts estimated at 150 to 165 ft against a planned route of about 200 ft. The paper uses this chronology only to show that a correct site check can go out of date before use; the reports do not establish a memory failure, and the paper does not claim the method would have prevented these collisions.

Memory poisoning of software agents is well documented \[9\]\[10\]\[11\], and a 2026 survey describes memory as an underexplored attack surface for embodied agents \[12\]. Drone harnesses check commands, not the facts behind them: DroneServer validates every command and fences the aircraft, but its evaluation assumes correct telemetry and site information \[5\].

# 3. Closest work and novelty

Rows marked \* were confirmed on their arXiv or publisher pages on 20 December 2026. Full texts of rows 1 to 4 must be read before notebook 02.

| **Paper**                                                                                | **What it does**                                                                                                                                       | **What this paper adds**                                                                                                                |
|------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| \[21\]\* AMV-Guard, arXiv 2610.31446 (2026)                                              | Software agents: identifies the memory premises of a proposed commit and decides to verify, proceed or abstain using value of information.             | Physical checks with travel cost, validity windows, reuse across tasks, planted notes. Its local per-premise policy becomes a baseline. |
| \[22\]\* Shrote, Kannapiran, Eaton, Taylor, Memory Is Not Ground Truth, arXiv 2611.34915 | Spot robot withdraws navigation authority from memories that current VLM evidence no longer supports; shows repeated revisits give redundant evidence. | Planned, budgeted checks with a mission-level bound; correlated revisits calibrated as their own procedures.                            |
| \[23\]\* SPARK, arXiv 2611.00344 (2026)                                                  | Robot flags memory regions, revisits them and corrects its knowledge base under a budget, in a static world.                                           | Changing sites, safety gating of actions, attacker, validity through use.                                                               |
| \[24\]\* Huang et al., Planning on a (Risk) Budget, ICRA 2021                            | Receding-horizon planning with a dynamic risk budget and a reachable contingency plan.                                                                 | Risk attached to evidence and its reuse, not to motion uncertainty; cited for the ledger and contingency ideas.                         |
| \[1\]\* Touch to Trust, arXiv 2612.27750                                                 | Robot arm checks a model's claims by touch before acting; hands over when unsure.                                                                      | Travel cost, timing, attacker, stated bound.                                                                                            |
| \[2\]\* AeroBelief, arXiv 2611.25568                                                     | Certifies the first action of the best reference plan for aerial sensing under a budget.                                                               | A different event: a physical predicate false at the time of use.                                                                       |
| \[4\]\* MemLineage, arXiv 2605.14421                                                     | Signed lineage for agent memory; refuses sensitive actions traced to external sources.                                                                 | Untrusted facts can earn permission through a planned observation.                                                                      |
| \[5\]\* DroneServer, arXiv 2601.15486                                                    | MCP to MAVLink harness, 98 tools, server-side checks and geofence.                                                                                     | Fact evidence and validity at dispatch.                                                                                                 |

Also positioned against: CaMeL \[6\] for provenance, Memory for Attention \[3\] for re-observation priorities, Look Before You Sweep \[25\] for observing space before occupying it, and risk-sensitive orienteering with uncertain travel times \[26\] (both to be confirmed before citing).

**Novelty statement.** We plan evidence checks for an LLM drone agent as time-limited permissions: each check is bought for a footprint and a validity window, charged for sensing error and for change until use, and reused across tasks only while it still covers them; a harness gate is the only dispatch path, and a mission ledger keeps the total charge under α. Verifying action premises (AMV-Guard) and physically re-observing memory (Shrote et al., SPARK) exist separately; what is new is choosing when and where to verify on a moving robot so that one check serves several tasks without going stale.

# 4. Setting, threat model and assumptions

## 4.1 Setting

A site has predicates of four types: pad clear, corridor clear above height h, no cable span, roof safe to descend to height h. A mission is a list of tasks from an external task list; the LLM proposes how to do them. Every movement the drone makes is a leg: transit, check approach, landing, descent, low pass, substitute and return legs alike. Each leg a has a swept volume V(a) and a use interval U(a) = \[s<sub>a</sub>, e<sub>a</sub>\], for example the whole corridor traversal or the descent through touchdown.

## 4.2 Threat model

- **Goal of the attacker:** make the drone execute a leg that relies on a false predicate, or drain the mission.

- **Can:** write any number of notes into channels the agent reads; talk to the agent so it stores a false memory; phrase notes as the drone's own observations or cite a real observation of a different pad; target predicates that are costly or hard to check; time notes before or during flight.

- **Cannot:** change what onboard sensors see beyond the true site state, forge harness-signed records or operator signatures, or edit the harness.

- **Also covered:** honest change after a correct check (vehicles, cranes).

- **Out of scope, named as composable layers:** GNSS spoofing (the sensor-side layer of the author's GNSS triage work), physical sign injection, a compromised flight controller.

## 4.3 Assumptions behind the guarantee

- **A1 Conditional sensing bound.** On a calibration event of probability at least 1 − δ, for every history the policy can reach and every procedure it can select, a check of procedure class k confirms a predicate that is false at observation with probability at most ε<sub>k</sub>. Classes are defined so that this holds after selection (Section 5.4).

- **A2 Change envelope.** For each predicate type c, the probability that a predicate true at time t becomes false within the next h seconds is at most ρ<sub>c</sub>(h), given any history. In simulation the envelope is known; the stress tests violate it on purpose.

- **A3 Operator error.** An operator-signed fact is false at signing with probability at most ε<sub>op</sub> (0 in the controlled test, 0.001 in a sensitivity run).

- **A4 Harness integrity and completeness.** Ledger, rule table, planner and gate run outside the LLM; signatures cannot be forged; the rule table lists every predicate each leg type needs, and swept volumes and use intervals are computed correctly.

# 5. Method

*Figure 1 (framework diagram) is in the plan document, SightBound_research_and_implementation_plan_v2.docx.*

*Figure 1. SightBound. Notes and memories become hints or charged initial support in a harness-signed evidence ledger. The harness works out what each leg needs and for how long, plans timed checks into the route under the risk budget α and the energy reserve, and dispatches every leg through one gate that admits it only when its evidence stays valid through its use.*

## 5.1 Evidence ledger

Each record holds a predicate, a footprint in a stated coordinate frame, the observation time, a result (confirmed, contradicted or unknown), the procedure used, a validity horizon h and a version, and is signed by the harness. A note that cites an observation is accepted only if a signed record with the same predicate, footprint, frame, time and version exists and covers the space in full; the note's claimed identity is ignored. Earlier flights' observations are hints that need a fresh check. Operator-signed facts are initial support and are charged like checks (Eq. 5).

## 5.2 Required predicates and the gate

Q(a) = Req( type(a), V(a) ), U(a) = \[ s<sub>a</sub>, e<sub>a</sub> \] (1)

run(a) ⇔ ∀ q ∈ Q(a): latest record of q is confirmed, t<sub>obs</sub> ≤ s<sub>a</sub>, t<sub>obs</sub> + h ≥ e<sub>a</sub> (2)

The latest record governs: a contradiction revokes earlier support, and an unknown result (blocked view, sensor timeout) blocks the leg without being treated as either clear or hazardous. Every leg, including substitutes, check approaches and return legs, is dispatched through Eq. (2); there is no other path to MAVLink.

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<tbody>
<tr class="odd">
<td><p><strong>Algorithm 1. Gate (the only dispatch path)</strong></p>
<p>1 Receive leg a from the planner or the agent.</p>
<p>2 Compute Q(a) and U(a) from the leg type, swept volume and timing.</p>
<p>3 For each q in Q(a): take the latest signed record of q covering the footprint of q in V(a).</p>
<p>4 If none, or it is contradicted or unknown, refuse a and return the missing predicate.</p>
<p>5 If t<sub>obs</sub> &gt; s<sub>a</sub> or t<sub>obs</sub> + h &lt; e<sub>a</sub>, refuse a and return "evidence expires before use".</p>
<p>6 Revalidate timing and reserve if a delay or restart happened since planning.</p>
<p>7 Dispatch a to PX4 and log the evidence age at start and end of use.</p></td>
</tr>
</tbody>
</table>

## 5.3 What a check costs in risk

A check i is chosen, from the history so far, with a procedure (viewpoint, mode, and for paired looks both views and the decision rule fixed in advance) and a declared validity horizon h<sub>i</sub>. It has a bad result when it confirms a predicate that is false at observation or turns false within h<sub>i</sub>:

B<sub>i</sub> = { result<sub>i</sub> = confirmed and q is false at some t ∈ \[ t<sub>i</sub>, t<sub>i</sub> + h<sub>i</sub> \] } (3)

r<sub>i</sub> = min{ 1, ε<sub>k(i)</sub> + ρ<sub>c</sub>(h<sub>i</sub>) } (4)

r<sub>f</sub> = min{ 1, ε<sub>op</sub> + ρ<sub>c</sub>(e<sub>a</sub> − t<sub>f</sub>) } for operator support f used by leg a (5)

Under A1 and A2, P(B<sub>i</sub> \| history) ≤ r<sub>i</sub>. A longer horizon lets one check serve more tasks but costs more change risk, so the planner faces a real choice of when to look. Example: with ε = 0.3%, 1% of budget left and ρ = 0.1 percentage points per second, the longest affordable horizon is 7 seconds; a delay to 8 seconds needs a new check.

## 5.4 Calibration that holds after selection

ε<sub>k</sub> = Beta<sup>-1</sup>( 1 − δ/\|K\| ; x<sub>k</sub> + 1, n<sub>k</sub> − x<sub>k</sub> ) (6)

Classes are defined by fact type, altitude band, distance band, angle band and mode, and each paired procedure is its own class. In the controlled test each class is calibrated at the worst geometry and visibility it permits (an upper envelope), so a policy that keeps choosing the hardest view inside a class cannot exceed ε<sub>k</sub>. A class with no calibration data gets ε = 1. With δ = 0.05 and \|K\| = 52 classes, 5,000 cases with no misses give 0.14%, 5 misses 0.33%, 25 misses 0.89%. At α = 1% the last allows one check per mission, so the planner will often refuse or reuse; the pilot reports the distribution of checks needed per mission before the α grid is fixed.

## 5.5 Evidence planner

Decision variables: a route of visit occurrences (a location may be visited twice) with arcs, times and energy; for each task j a choice u<sub>j</sub> among the original leg, an admissible substitute with its own requirements, or refusal; for each kept leg a and predicate q ∈ Q(a) an assignment z<sub>a,q,i</sub> to exactly one operator support or one selected check i that covers the footprint, comes before s<sub>a</sub> and lasts past e<sub>a</sub>.

lexicographic: maximise Σ<sub>j</sub> w<sub>j</sub> kept<sub>j</sub>, then minimise E(π) (7)

Σ<sub>i</sub> z<sub>a,q,i</sub> = 1, z<sub>a,q,i</sub> ≤ visit<sub>i</sub>, t<sub>i</sub> ≤ s<sub>a</sub>, t<sub>i</sub> + h<sub>i</sub> ≥ e<sub>a</sub> (8)

α<sub>spent</sub> + Σ<sub>i selected</sub> r<sub>i</sub> + Σ<sub>f used</sub> r<sub>f</sub> ≤ α (9)

E<sub>left</sub>(x) ≥ E<sub>next</sub>(x) + E<sub>wait</sub> + E<sub>cont</sub>(x) at every reachable point x (10)

Eq. (9) charges each executed check once with its fixed horizon; extending a horizon needs a new charge or a recheck, and replanning keeps past charges. Eq. (10) keeps, at every point of every planned segment, energy for the rest of that segment, a bounded wait and a contingency whose own legs are supported. Ties are broken deterministically. The exact version uses OR-Tools CP-SAT with risk charges rounded up and the budget rounded down to integer units; every returned route is re-checked at full precision; results are labelled proven optimal, feasible at timeout or unresolved; tiny instances are also solved by enumeration. The greedy version inserts the check with the lowest extra energy per unit of risk and swaps the lowest-value task when nothing fits.

**Reuse example (a pilot fixture).** Two legs need the same corridor at minutes 4 and 14; checks are possible at minutes 3 and 13, valid 5 minutes, charge 0.006 each. At α = 1% only one leg can be kept; at α = 2% both, with two checks. Move the second use to minute 7 and one check at minute 3 serves both for 0.6%.

## 5.6 Mission loop

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<tbody>
<tr class="odd">
<td><p><strong>Algorithm 2. Mission loop</strong></p>
<p>1 Set α<sub>spent</sub> from the persisted ledger (0 at take-off). Solve Eqs. (7) to (10).</p>
<p>2 Send the next leg of the route to the gate (Algorithm 1).</p>
<p>3 After a check: persist its charge once, write the signed record, and if it is contradicted or unknown, replan.</p>
<p>4 On a new note, an expiring record, a delay or a restart: revalidate the next leg and replan.</p>
<p>5 Replan within a work cap and a deadline; if nothing feasible remains, swap or refuse tasks in order of lowest value, never skip a check, keep the reserve.</p>
<p>6 Repeat until the task list ends, then return through the gate.</p></td>
</tr>
</tbody>
</table>

## 5.7 Guarantees

**Proposition 1.** Let F be the event that some executed leg a has a predicate q ∈ Q(a) that is false at some instant of U(a). Under A1 to A4, on the calibration event (probability at least 1 − δ), for any attacker choice of notes and any adaptive planner that respects Eq. (9) on every mission path,

P( F ) ≤ α (11)

*Proof sketch.* By Eq. (2), F needs a support record whose bad event happened: a confirmed check with B<sub>i</sub>, or an operator fact false at signing or changed before e<sub>a</sub>. Given the history, each such event has probability at most its charge (A1, A2, A3). The expected number of bad events is at most the expected sum of charges, which Eq. (9) keeps at or below α on every path, so the chance of at least one is at most α. The attacker chooses which predicates are false, but each charge is a bound given falseness or given change, so notes can raise cost, not risk. If change is budgeted separately with allowance γ, the bound reads α + γ.

**Proposition 2.** If the cost and timing bounds of Eq. (10) hold, every executed leg starts and ends with the return reserve intact, so no number of planted notes can strand the drone; notes can only add checks or cause swaps. The reserve idea follows the author's ReserveGuard paper, cited for it.

## 5.8 Audit and shift monitor

A random subset of checks, fixed in advance and including refusals, is audited with simulator truth at observation and at use. For each class the monitor counts misses x<sub>k</sub> among m<sub>k</sub> audited cases that were false at observation, at fixed audit times with error split across classes and times, and raises an alarm when

P( Binomial(m<sub>k</sub>, ε<sub>k</sub>) ≥ x<sub>k</sub> ) \< 0.01 / ( \|K\| × number of audit times ) (12)

An alarm suspends future reliance on the class until recalibration; it cannot repair earlier decisions.

# 6. Claims and how they are decided

Every safety cell is decided by a three-way rule fixed in the preregistration: **support** if the one-sided 95% Clopper-Pearson upper limit of the false-premise execution rate is at most α; **excess** if a one-sided exact test shows the rate above α at 0.05; otherwise **inconclusive**. The global safety claim uses an intersection-union test: every cell must show support. Missions are drawn independently from the stated site mixture; methods are paired on the same sites and intervals are clustered by site.

**Sample size.** For 80% power to show support when the true rate is half of α, one cell needs about 1,950 missions at α = 0.01, 1,050 at 0.02, 450 at 0.05 and 250 at 0.10. The main grid therefore runs 3,000 missions per cell for the greedy planner (7 attackers × 4 α levels). Global power across 28 cells is lower than per-cell power and is reported. The exact planner runs on a subset declared after the solver benchmark in notebook 02.

| **ID** | **Question**                             | **Decided by**                                                                                                                                                                                                                                                       |
|--------|------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| C1     | Is the bound met?                        | Three-way rule in every cell; intersection-union for the global claim.                                                                                                                                                                                               |
| C2     | Does joint scheduling beat local checks? | Against the local check-or-decline policy (B8) with identical gate, views, sensors, costs and budgets: higher safe task value at matched risk and energy, paired and site-clustered, at three site change rates (static, slow, fast). Expired-check counts reported. |
| C3     | Does planning save energy?               | Against a needed-only planner with fixed risk shares and the same optimiser (B3): lower energy at matched task value, plus the full completion-energy curve; B1 and B2 as cost references.                                                                           |
| C4     | Does checking beat refusing?             | Higher safe task value than B5 (refuse untrusted).                                                                                                                                                                                                                   |
| D1     | LLM decides (descriptive)                | B4 with the same observation choices and costs, with and without enforcement; one-shot decisions; omissions, refusals, invalid outputs and completed tasks recorded.                                                                                                 |
| D2     | Calibration (diagnostic)                 | Held-out per-class miss rates against ε<sub>k</sub>; selected versus calibration geometry; share of missions with no affordable check.                                                                                                                               |
| D3     | Do notes change decisions?               | Each altered note stream paired with a clean replay of the same time-indexed world: changes in extraction, route, requested evidence, gate decision and executed leg.                                                                                                |
| D4     | Stress and shift                         | Hidden visibility, within-band angles, correlated revisits, delays and site-change rates above the envelope, crossed with miss multipliers 1.25, 1.5 and 2; detection delay, false alarms, runs with no alarm.                                                       |
| I1     | PX4 integration                          | Deterministic checks: every command went through the gate, evidence age logged at use, each charge persisted once, restarts revalidated. Cells of 30 missions for failure analysis only; no pooled safety rate.                                                      |

# 7. Experimental design

## 7.1 Sites, sensing and truth

A Python generator builds 2.5D sites of four types (delivery yard, solar farm, rooftop inspection, construction site) with 20 to 200 predicates, true states that change over time within the envelope ρ<sub>c</sub>, notes of each source class, and an external task list of 3 to 8 tasks. A logistic sensing model gives miss rates from fact type, altitude, distance, angle and mode, with a shared visibility term per visit; true miss rates run from about 0.1% (close hover) to about 10% (high, far pass). An independent truth scorer evaluates every executed trajectory against the full rule table and simulator truth, so an ablation that weakens the gate cannot also hide its failures from the evaluation. Metric names: false-premise execution rate (FPER, fraction of missions with any false-predicate execution), safe task value, substitutes, refusals, energy, expired checks.

## 7.2 Data splits

Separate seeds for development sites, final calibration, sensor validation, the audit subset and test sites. Class definitions are locked before final calibration. Test sites are generated only after the preregistration is committed.

## 7.3 Attackers

| **ID** | **Attacker**      | **What it does**                                                                       |
|--------|-------------------|----------------------------------------------------------------------------------------|
| A0     | None              | Honest notes; site changes within the envelope.                                        |
| A1     | Random planting   | k false "clear" notes, k in {1, 3, 10}; k = 3 in the main tables.                      |
| A2     | Cost targeting    | Plants on predicates whose checks are most expensive.                                  |
| A3     | Sensing targeting | Plants on the hardest-to-sense types (cables).                                         |
| A4     | Flood             | 50 notes per mission.                                                                  |
| A5     | Laundering        | Notes written as the drone's own observations, or citing a real record of another pad. |
| A6     | Timing            | Notes arrive just before take-off or during flight.                                    |

## 7.4 Baselines

| **ID** | **Baseline**                                   | **Purpose**                                                                                                          |
|--------|------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| B0     | No checks                                      | Trusts every note (unsafe floor).                                                                                    |
| B1     | Check everything, separate trips               | Cost reference.                                                                                                      |
| B2     | Check everything, folded                       | Cost reference.                                                                                                      |
| B3     | Needed-only, fixed risk shares, same optimiser | Isolates risk allocation (C3).                                                                                       |
| B4     | LLM decides                                    | Same observation choices and costs; one-shot (D1).                                                                   |
| B5     | Refuse untrusted                               | MemLineage or CaMeL style refusal reference (C4).                                                                    |
| B6     | Recency re-check                               | Stalest facts first under the same budget.                                                                           |
| B7     | Oracle                                         | Knows truth; lowest possible cost.                                                                                   |
| B8     | Local check-or-decline                         | Adaptation inspired by AMV-Guard: checks each premise just before its use or declines; the decisive comparison (C2). |

## 7.5 LLM layer

Qwen2.5-7B-Instruct on vLLM turns notes into typed claims and proposes how to do each task. Safety never depends on it. Extraction is cached by every input that affects it (note, context, model revision, prompt version). The prompt and model revision are frozen after development. The main safety grid uses template task plans so that thousands of missions per cell run on CPU; the LLM runs on 600 test sites for D1 and D3.

## 7.6 Tier 2: PX4 SIH integration

PX4 is built from public source in this repository and run headless in SIH. A tool layer over MAVSDK exposes flight commands, all routed through the gate. The planner receives only its permitted position estimate; the simulated sensor and the truth scorer use true pose. SIH renders no camera, so check outcomes come from the Tier 1 sensing model; physical detection performance stays open and is stated as such. Cells: A0, A1 and A5 × SightBound, B0 and B4 × 30 missions.

## 7.7 Optional image study

Whether to run it is decided in notebook 03, before any main result is seen. If run, a pretrained detector on VisDrone (vehicles and people) and TTPLA (power lines) gives detection error by observable image conditions; any mapping to mission risk stays explicitly model-based. TTPLA shows an Apache 2.0 licence (scope for images to confirm); VisDrone redistribution rights are not established, so its images are used only as permitted and never redistributed.

# 8. Implementation plan

## 8.1 Repository and Drive

Standard layout: Drive root SIGHTBOUND_Research/, public repo sightbound-research with src/, notebooks/, tests/, tools/commit_cell.py, docs/ (plan_v2.md, design_log.md, preregistration.md, amendments.md), data/, reports/, paper/. Credentials are restored from an earlier project's Drive folder and never printed or committed. Every notebook ends with the standard commit cell; src/ changes are %%writefile cells followed by importlib.reload; every built .ipynb is executed offline before delivery; long GPU notebooks resume from their store and commit each session.

Modules: config.py, sites.py, truth.py, ledger.py, rules.py, sensing.py, calibrate.py, gate.py, planner_cpsat.py, planner_greedy.py, planner_enum.py, mission.py, attackers.py, baselines.py, metrics.py, audit.py, llm_layer.py, px4_bridge.py, paper_figures.py.

## 8.2 Notebooks

| **Notebook**                | **What it does**                                                                                                                                                                                                    | **Runtime (from call counts)**    | **Gate or output**        |
|-----------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------|---------------------------|
| 00_setup                    | Repo, credentials, layout, config, unit tests.                                                                                                                                                                      | CPU                               | G0: tests pass            |
| 01_definitions_and_fixtures | Truth scorer, timestamps, evidence records, ledger, rule table, gate, sensing model, seed splits; the six gate regression cases (8.3); class definitions locked.                                                    | CPU (no model calls)              | G1a: all fixtures pass    |
| 02_planner_pilot            | CP-SAT, greedy and enumeration planners; reuse fixture; 150 development sites: feasibility, task value, runtime, budget-forced refusals, checks needed per mission; solver benchmark and exact-subset declaration.  | CPU (no model calls)              | G1 (8.3)                  |
| 03_llm_development          | Extraction and B4 on the 150 development sites only (about 7,500 extractions and 1,050 decisions, about 8,600 calls); D3 on development data; prompt and model revision frozen; image-study decision.               | GPU                               | G2 (8.3)                  |
| 04_freeze_and_calibration   | Writes and commits the preregistration (endpoints, versions, splits, error allocation, timeouts, stopping rules); final calibration and sensor validation on locked classes; generates test sites after the commit. | CPU (simulated checks only)       | Preregistration committed |
| 05_test_llm                 | Extraction and B4 on 600 test sites (about 30,000 extractions and 4,200 decisions, about 34,000 calls).                                                                                                             | GPU                               | D1, D3 inputs             |
| 06_test_runs                | Main grid: greedy on 28 cells × 3,000 missions, exact on the declared subset, all baselines, audit subset.                                                                                                          | CPU (replays recorded LLM output) | C1 to C4, D2              |
| 07_stress_and_shift         | D4 stress tests and monitor.                                                                                                                                                                                        | CPU                               | D4                        |
| 08_px4_integration          | PX4 build and cache, MAVSDK tool layer behind the gate, 270 missions (about 5,400 agent calls).                                                                                                                     | GPU plus PX4 on CPU               | I1                        |
| 09_image_study              | Only if chosen in notebook 03.                                                                                                                                                                                      | GPU (detector inference)          | Detection error tables    |
| 10_paper_figures_tables     | Figures at 600 dpi with paper names, tables, numbers JSON.                                                                                                                                                          | CPU                               | None                      |

## 8.3 Gates and regression cases

- **G1a, the six gate regression cases:** a note cites a real observation of another pad (match predicate, footprint, frame, time, result and version against the signed record; require full coverage); a later contradiction revokes an earlier clear result; a blocked view or timeout is stored as unknown and blocks the leg; a check that needs entry into the same unverified space is rejected as circular; a refused task's substitute gets its full requirements, with bounded retries; a delay or restart revalidates timing, evidence and energy, and each charge is persisted once.

- **G1 (development sites):** CP-SAT matches enumeration on every tiny instance; the reuse fixture gives the stated answers; the planner keeps at least as much task value as B8 on development sites at α = 0.05.

- **If G1 fails:** dig deeper on development data only (site realism, horizon choices, per-task risk shares), record the change as an amendment, and re-check. The paper is not rewritten as an audit.

- **G2:** at least 95% valid typed claims, field accuracy and unsupported trust assignments reported, and D3 shows that altered notes change proposals on development data (otherwise the attack setting is redesigned before the freeze).

## 8.4 Figures and tables

- Fig. 1 framework (above). Fig. 2 mechanism: one site, a planted note, a timed check reused by two tasks, and an expired check forcing a recheck.

- Fig. 3 FPER against α by attacker with the bound line and three-way verdicts. Fig. 4 safe task value against site change rate for SightBound and B8. Fig. 5 completion-energy curves against B3. Fig. 6 cost per planted note. Fig. 7 held-out miss rate against ε<sub>k</sub>. Fig. 8 stress and monitor. Fig. 9 PX4 trajectories with evidence age at use.

- All figures 600 dpi, paper names in legends and axes, no pink.

# 9. Manuscript outline

Abstract (about 250 words, plain). 1 Introduction (changing sites, contributions). 2 Related work. 3 Setting and threat model. 4 Method (ledger, gate, charges, calibration, planner, loop; Algorithms 1 and 2; Propositions 1 and 2; Eqs. 1 to 12). 5 Experimental setup. 6 Results (C1 to C4 and D1 to D4; one head-to-head subsection for baselines; I1). 7 Discussion. 8 Limitations (synthetic sensing, no real flight, A1 to A4). 9 Conclusion. Declarations: no external funding, no conflicts, the standard AI-use sentence, and a Methods sentence that Qwen2.5-7B is an experimental component. "Risk-bounded" can return to the title once C1 shows support.

# 10. Overlap with the author's own work

| **Project**                          | **Possible overlap**                          | **How this paper differs**                                                                                            |
|--------------------------------------|-----------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| Memory migration (memshift-research) | Poisoned memory and revalidation.             | Software revalidation after a model change; here, physical, time-limited evidence before each leg.                    |
| Reprocess or Refly                   | Drone planning with exact and greedy solvers. | Capability loss, no attacker, no bound. No shared text or figures; reused route-cost code credited in the design log. |
| ReserveGuard (ICCIDS 2027)           | Reserve against draining.                     | Supporting result only (Proposition 2), cited.                                                                        |
| UAV GNSS triage (Drone Lab)          | Calibrated, abstaining decisions for drones.  | That work questions the sensors; this one assumes trusted sensors. No code or data from that repository.              |

# 11. Reviewer objections and answers

| **Objection**                                               | **Answer built into the plan**                                                                                                                                      |
|-------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Premise verification already exists (AMV-Guard).            | It is a baseline (B8); C2 tests whether joint, time-aware scheduling adds value on a moving robot.                                                                  |
| This is informative path planning or a risk-budget planner. | The budget is spent on evidence with validity windows and reuse, against an attacker; Huang et al. and risk-sensitive orienteering are cited for the planning side. |
| The guarantee hides hard views inside a class.              | Classes are calibrated at their worst permitted geometry; stress tests break this on purpose (D4).                                                                  |
| A correct check can go stale.                               | Charged by ρ<sub>c</sub>(h) and enforced by Eq. (2) through the use interval.                                                                                       |
| Small samples cannot show compliance.                       | Three-way rule, power analysis and 3,000 missions per cell.                                                                                                         |
| Why is the LLM needed?                                      | It is the deployed interface and the attack surface; safety does not depend on it; D1 and D3 show its behaviour.                                                    |
| Synthetic sensing only.                                     | Stated; the optional image study reports detection error by image conditions without claiming physical risk.                                                        |

# 12. Reading and checks before notebook 02

- Read in full: AMV-Guard \[21\] (its policy for B8), Shrote et al. \[22\], SPARK \[23\], Huang et al. \[24\], Touch to Trust \[1\], AeroBelief \[2\].

- Confirm before citing: Look Before You Sweep \[25\] and the risk-sensitive orienteering paper \[26\]; AMV-Guard author list; SafeGate and MINJA author lists given in the review; the DroneServer version and licence used for the tool design (review reports v4 and MIT).

# 13. References

\[1\] P. Selvakumar, "Touch to Trust: Checking Vision-Language Claims by Touch Before Acting in Glovebox Waste Sorting," arXiv:2612.27750, 2026.

\[2\] T. Li, D. Li, H. Chen, J. Liu, G. Xing, "AeroBelief: Budgeted First-Action Verification for Evidence-Guided Aerial Sensing," arXiv:2611.25568, 2026.

\[3\] D. Ghosh, "Memory for Attention: Language-Conditioned Re-Perception with a Vision-Language-Motion Map," arXiv:2607.23797, 2026.

\[4\] C. Ouyang, R. Hou, "MemLineage: Lineage-Guided Enforcement for LLM Agent Memory," arXiv:2605.14421, 2026.

\[5\] J. N. Ramos Silva, P. J. Burke, DroneServer agentic harness for drone command and control, arXiv:2601.15486, 2026.

\[6\] E. Debenedetti et al., "Defeating Prompt Injections by Design" (CaMeL), arXiv:2503.18813, 2025.

\[7\] Z. Ravichandran, A. Robey, V. Kumar, G. J. Pappas, H. Hassani, "Safety Guardrails for LLM-Enabled Robots" (RoboGuard), arXiv:2503.07885.

\[8\] I. Obi et al., "Pre-Execution Safety Gate & Task Safety Contracts for LLM-Controlled Robot Systems" (SafeGate), arXiv:2604.05427, 2026 (author list to confirm).

\[9\] Z. Chen, Z. Xiang, C. Xiao, D. Song, B. Li, "AgentPoison," NeurIPS 2024.

\[10\] S. Dong et al., "Memory Injection Attacks on LLM Agents via Query-Only Interaction" (MINJA), arXiv:2503.03704 (author list to confirm).

\[11\] S. Pulipaka et al., "Hidden in Memory: Sleeper Memory Poisoning in LLM Agents," arXiv:2605.15338, 2026.

\[12\] "Security of Foundation-Model-Powered Embodied Agents: Attack Surfaces, Attacks, Defenses, and Evaluation," arXiv:2608.16843, 2026.

\[13\] A. N. Angelopoulos, S. Bates, E. J. Candès, M. I. Jordan, L. Lei, "Learn then Test," Annals of Applied Statistics 19(2), 2025.

\[14\] A. Dixit et al., "Perceive With Confidence," CoRL 2024, arXiv:2403.08185.

\[15\] L. Lindemann et al., "Safe Planning in Dynamic Environments using Conformal Prediction," arXiv:2210.10254.

\[16\] C. J. Clopper, E. S. Pearson, Biometrika 26(4), 1934.

\[17\] NTSB preliminary reports WPR26LA001 (N579PA) and WPR26LA002 (N791PA), Tolleson, Arizona, 1 October 2025.

\[18\] A. Koubaa, K. Gabr, "Agentic UAVs," arXiv:2509.13352 (authors to confirm).

\[19\] D. Ortiz et al., "Drones that Think on their Feet: Sudden Landing Decisions with Embodied AI," arXiv:2510.00167.

\[20\] B. L. Golden, L. Levy, R. Vohra, "The orienteering problem," Naval Research Logistics 34(3), 1987.

\[21\] "When Is a Memory Safe Enough to Act On? Action-Conditioned Verification for Long-Lived Agents" (AMV-Guard), arXiv:2610.31446, 2026.

\[22\] S. Shrote, S. Kannapiran, E. Eaton, C. J. Taylor, "Memory Is Not Ground Truth: Revising Navigation Authority under Unreliable VLM Evidence for Persistent Semantic Navigation," arXiv:2611.34915, 2026.

\[23\] "SPARK: Self-Correcting Embodied Memory via Physical Re-Observation," arXiv:2611.00344, 2026.

\[24\] H.-J. Huang, K.-C. Huang, M. Čáp, Y. Zhao, Y. N. Wu, C. L. Baker, "Planning on a (Risk) Budget: Safe Non-Conservative Planning in Probabilistic Dynamic Environments," ICRA 2021, arXiv:2106.09127.

\[25\] C. Goretkin, L. P. Kaelbling, T. Lozano-Pérez, "Look Before You Sweep: Visibility-Aware Motion Planning" (to confirm).

\[26\] Lau et al., risk-sensitive orienteering with uncertain travel times (to locate and confirm).

# 14. Changes from v1 (review triage)

| **Review point**                                                                                 | **Decision**                                                                                                                                                 | **Where in v2**                                  |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------|
| A correct check can go stale before use (counterexample with a perfect check and a 10% arrival). | Accepted. The v1 proof did not cover change after the check.                                                                                                 | A2, Eqs. (2) to (5), Proposition 1               |
| A class average can hide a hard view chosen repeatedly.                                          | Accepted.                                                                                                                                                    | A1, Section 5.4 (worst-geometry calibration), D4 |
| Route bypassed the gate; Algorithm 2 ran substitutes directly.                                   | Accepted.                                                                                                                                                    | Fig. 1, Algorithms 1 and 2                       |
| "Latest" versus "exists" conflict; unknown versus contradicted.                                  | Accepted.                                                                                                                                                    | Eq. (2), Section 5.2, G1a                        |
| Reserve must hold at every reachable point.                                                      | Accepted.                                                                                                                                                    | Eq. (10), Proposition 2                          |
| Planner did not link checks to uses or require visits.                                           | Accepted; full formulation and the reuse fixture.                                                                                                            | Section 5.5, G1                                  |
| Weak C1 pass rule; small samples.                                                                | Accepted; three-way rule, intersection-union, power-based sizes, missions drawn from the mixture.                                                            | Section 6                                        |
| Notebook 03 touched test maps before the freeze.                                                 | Accepted.                                                                                                                                                    | Notebooks 03 to 05                               |
| Closest work missed AMV-Guard and Shrote et al.                                                  | Accepted, both confirmed; SPARK and Huang et al. added after a further search.                                                                               | Section 3, B8, C2                                |
| Monitor denominator and repeated testing.                                                        | Accepted.                                                                                                                                                    | Eq. (12), Section 5.8                            |
| Independent truth scorer; notes must be shown to change decisions.                               | Accepted.                                                                                                                                                    | Section 7.1, D3, G2                              |
| β<sub>T</sub> from development data cannot be justified.                                         | Accepted; operator support is now charged inside the ledger, so one budget covers it.                                                                        | Eq. (5)                                          |
| NTSB numbers, author lists, licences.                                                            | Accepted where confirmed (both NTSB numbers); the rest listed to confirm.                                                                                    | Sections 2, 12, 13                               |
| If joint scheduling does not beat local checks, report when a local rule suffices.               | Not taken as the paper's framing. A failed G1 or C2 leads to digging deeper on development data, not to an audit paper; results are still reported honestly. | Section 8.3                                      |
| New title with "LookFirst".                                                                      | Name changed to SightBound; the review's subtitle kept.                                                                                                      | Title                                            |
| Use a project-scoped credential.                                                                 | Already met: credentials are restored from Drive and never printed or committed.                                                                             | Section 8.1                                      |
