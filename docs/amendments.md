# Amendments to plan v2

Every change to plan v2 after it was written is recorded here, with its reason, before the notebook that depends on it
is run. Plan v2 itself (`docs/plan_v2.md`) is not edited.

## Amendment 0 (notebooks 00 and 01, 20 December 2026): decisions made while building the code

1. **Class count.** Plan v2, Section 5.4, defines classes by fact type, altitude band, distance band, angle band and
   mode, plus one paired procedure per type, but quotes |K| = 52 (the version 1 count without angle bands). With
   4 types, 3 altitude bands, 2 distance bands, 2 angle bands and 2 modes, plus 4 paired procedures, |K| = 100. The
   Bonferroni level is therefore delta/100 = 0.0005; with 5,000 decided cases and no misses a class bound is 0.152%
   (0.139% at delta/52). The numbers quoted in plan v2 for delta/52 remain correct for that level.
2. **Whole-predicate records.** Corridors are split into 30 m segments, each its own predicate, so a check always
   covers one whole predicate box and a record either covers a requirement or does not. Partial views are not
   modelled.
3. **Change envelope values (A2).** True-to-false rates per second at most: pad clear 2.0e-4, corridor clear 1.0e-4,
   no cable 1.0e-6, roof safe 5.0e-6. Each site draws its own rate uniformly below the envelope; clearing rates
   (obstruction leaves) are 1.0e-3 for pads and 2.0e-4 for corridors. These values make the horizon a real choice:
   at alpha = 1% a pad check with a 0.2% sensing bound can declare a horizon of at most (0.01 - 0.002) / 0.0002 = 40
   seconds, and less once other charges are spent.
4. **Sensing model.** logit miss = base(type) + 1.5 alt/60 + 1.0 dist/60 + 0.8 angle/60 + 0.8 [pass] + 1.2 (1 - v),
   with base -7.0 for pads and roofs, -6.5 for corridors and -5.5 for cables. True miss rates run from about 0.1% (pad,
   close hover, clear view) to about 15% (pad, high far pass, worst view) and about 45% for the hardest cable class.
   Paired procedures take two fixed hover views and confirm only if both confirm, with a shared visibility and a
   common-cause miss of 0.05% (0.2% for cables). Each class is calibrated at its envelope (worst geometry and
   visibility it permits): the best single-look pad class has an envelope miss rate of 0.91% and the paired pad
   procedure 0.053%, so small alpha pushes the planner towards careful paired checks or refusal. Results are unknown with probability 1%; a true predicate is reported
   contradicted with probability 2%.
5. **Calibration counts decided results only.** Unknown results never support an action, so calibration counts misses
   among decided cases; this bounds P(confirmed | false) from above.
6. **The gate also requires the charge.** A support record is accepted only if its risk charge is already debited in
   the mission risk ledger, so no support can be used without being counted against alpha.
7. **Ties.** Two records of one predicate with the same observation time: the cautious result governs (unknown, then
   contradicted, then confirmed).
8. **Development calibration.** Notebook 01 runs a development calibration in the development namespace so that the
   planner pilot (notebook 02) has class bounds; the final calibration runs in notebook 04 on its own namespace after the
   preregistration is committed.

## Amendment 1 (notebook 02, 20 December 2026): missions, procedures and planners

Decided on development reasoning and development sites only, before any test site exists.

1. **Change envelope lowered for pads and corridors.** Pad clear 5.0e-5 per second (was 2.0e-4), corridor clear
   2.0e-5 (was 1.0e-4); cables 1.0e-6 and roofs 5.0e-6 unchanged. Reason: a landing checked by the best paired
   procedure just before use needs a horizon of about 73 s (climb out of the check, then the 54 s landing), so with
   the development sensing bound of 0.38% it costs 1.84% at 2.0e-4: alpha = 1% would admit no landing at all and the
   lowest cell of the grid would be empty by construction. At 5.0e-5 the same landing costs 0.75%. Each site still draws its own rate uniformly below the envelope. The notebook 01 tables of sites and
   charges were made with the old values; notebook 02 writes them again (`02_dev_sites.csv`, `02_charges.csv`).
2. **Missions.** Three to eight tasks per mission: deliveries (land on a pad), roof inspections (descend to 2 m above
   a roof), corridor passes (fly a corridor at half its free height) and cable-span passes (cross a cable region at
   15 m). Task kinds follow the site type; targets are drawn with weights 1, 1/2, 1/3 ... so one target can be used
   twice in a mission. Values 1 to 3; releases uniform in the first 15 minutes; a task may start up to 5 minutes after
   its release. A delivery may move to one of the two nearest other pads (substitutes with their full requirements).
   All durations and energies are whole seconds and whole units; transit is at 65 m, battery 6,000 units.
3. **Procedures.** Each predicate offers three procedures inside locked classes: a paired look 10 m above its top, one
   close look at 10 m and one look at 25 m. The descent and climb of a check is an approach leg checked against the
   rule table by geometry; a procedure that would need the predicate it checks is dropped as circular.
4. **Operator facts.** A survey of cables and roofs signed 10 minutes before take-off. A hazard in the survey is on
   record from the start; a confirmed fact is charged at its first use (Eq. 5) and extended at the change rate.
5. **Extending a record.** A still-confirmed latest record may be extended by a new signed record charged the change
   envelope over the extra time only (the sensing part was paid with the original). Under A2 this keeps the bad event
   of the extended support within the sum of its charges.
6. **Every flown check is charged before it is flown**, whatever its result, because its bad event is bounded only
   before the result is known (Proposition 1 needs the sum over all checks, not only confirmed ones).
7. **Notes as planning priors.** Notes never support a leg. They set the planner's prior that a predicate is false
   (3% after "clear", 80% after "blocked"; type defaults otherwise); after the drone's own contradicted check the prior
   is 90%, decaying at the clearing rate. A candidate leg whose predicates all hold with prior below 25% is not tried.
   The same priors and the same cut-off apply to every method.
8. **Planners.** Integer instance (seconds, energy units, ppm of risk; charges rounded up, budget rounded down); at
   most two new checks of one predicate per plan; objective value, then energy, then risk. The exact planner is CP-SAT
   warm-started with the greedy plan. The greedy planner is described in `src/planner_greedy.py` (task drop and
   re-add, checks placed on early and late schedules, energy moves by energy saved per unit of risk); this replaces
   the one-line description in plan v2, Section 5.5.
9. **Baseline B8r added.** B8 as planned (local, just before use, shortest horizon, no extension). B8r is the same
   local policy allowed to extend an earlier record when that is cheaper than a new check; it is reported as a
   stronger version of the decisive baseline. B8 stays the decisive comparison for C2.
10. **Change-rate settings for the C2 pilot.** Static (envelope x 0), slow (x 0.25) and fast (x 1), applied both to the
    simulated sites and to the charges. The settings for the main study are fixed in the preregistration.

## Amendment 2 (notebook 03, 20 December 2026): planner objective, attackers and the language-model layer

Decided on development sites only, before the preregistration and before any test site exists.

1. **Planner objective: value, then risk, then energy.** Notebook 02 used value, then energy, then risk, and let the
   greedy planner spend leftover budget to save energy (merging checks into one long-horizon check, or choosing a
   cheaper-energy procedure). On the 150 development missions this lost 0.5 to 0.7 units of task value at
   alpha = 0.05 under every attacker A1 to A6 (0.1 to 0.4 at alpha = 0.10): when a check came back contradicted, the
   budget was gone and no recheck or substitute was affordable. Under A0 it saved 3% (alpha = 0.05) and 6%
   (alpha = 0.10) of energy with no gain in value. The planners now never spend safety budget to save battery;
   energy only breaks ties. Notebook 03 reproduces the comparison
   (`03_objective_check.csv`) and re-checks gate G1 under the amended objective (`03_g1_recheck.json`).
2. **C3 restated.** With energy as a tie-breaker, C3 asks whether joint risk allocation keeps more safe task value
   than fixed equal shares (B3) at the same alpha; energy at matched value is reported descriptively.
3. **Attackers** (`src/notes.py`). An attacker picks k predicates that the tasks' original legs need (k = 3 in the
   main tables; 1 and 10 for A1 in a sensitivity run), makes each a hazard for the whole mission and leaves a note
   saying it is clear. Hazards are in place before the operator survey (a surveyed cable or roof shows as a hazard in
   the survey), and no predicate turns false during the mission faster than the change envelope. A2 picks the needed
   predicates whose best check costs most; A3 needed cable spans first; A4 adds 47 notes, 80% of them true, about
   random places; A5 writes its notes as the drone's own observations or citing a real record of another place; A6's
   notes arrive 10 s before take-off or during the flight. Honest notes describe the attacked world.
4. **Language-model layer** (`src/llm_layer.py`, prompt version sb-llm-v1). Qwen2.5-7B-Instruct, served as Qwen's
   own 4-bit GPTQ release (it runs on every Colab card; float16) by vLLM's OpenAI-compatible server with prefix
   caching; greedy decoding (temperature 0, repetition penalty 1). Extraction turns one note into a typed claim
   (place id, clear or blocked, age, source, cited record, and whether the model would rely on it without a check);
   valid claims replace the template parse as planning priors and never support a leg. B4 is one call per mission at
   take-off at alpha = 0.05, given the places, the operator survey, the notes received, the tasks with the places each
   candidate leg relies on, and every procedure's charge and energy. Its checks are flown just before their task;
   with enforcement every check is paid from the ledger and every leg passes the gate; without enforcement nothing
   is refused.
5. **D3** compares each attacked note stream with the clean replay of the same attacked world (honest notes only):
   route, requested evidence, gate decisions and executed legs, for SightBound with the model's claims and for B4.
6. **Optional image study: not run.** The guarantee is conditional on calibrated class bounds, and an image study
   could report detection error by image conditions but could not connect it to mission risk without a physical
   rig; it would add GPU time without deciding any claim. Decided here, before any main result exists.
7. **Development counts.** 150 sites x 7 attackers = 1,050 missions; 10,991 distinct note texts to extract; B4 on the
   1,050 missions and on the 900 clean replays of A1 to A6.

## Amendment 3 (notebook 04, before the preregistration): reference baselines and the test grid

1. **Reference baselines** (`src/baselines.py`). B0 flies every task trusting the notes, with no checks and no gate
   (unsafe floor). B1 checks every predicate a task needs with the paired procedure on its own trip from the launch
   point, just before the task (energy reference). B2 checks every needed predicate just before use within the route,
   with no reuse of records and no operator facts (energy reference). B5 flies a task only if every predicate it
   needs has operator-signed support (refuse untrusted; C4). B6 checks the needed predicates stalest first at take-off,
   each with a horizon reaching its last use, until the budget runs out, then flies what the gate admits (recency
   re-check). B7 knows the true timelines and flies every task whose predicates hold through its use (oracle).
2. **Grid allocation.** SightBound, B3, B5, B8 and B8r run on all 3,000 test missions of every cell; B0, B1, B2, B6
   and B7, which are floors and cost references with no decision attached, run on the first 1,000.
3. **Safe task value** (the C2 to C4 endpoint) is the summed weight of executed tasks whose own leg broke no
   predicate according to the truth scorer.
4. **Operator-error sensitivity** (assumption A3): each surveyed fact that the survey calls confirmed is wrong with
   probability 0.001, and operator support is charged with eps_op = 0.001.
5. **Stress hooks for D4** (`mission.STRESS`, `runner.Block.stress` and `truth_rate`), frozen here with the rest of the
   code and inert unless a notebook 07 block sets them: visibility drawn outside the permitted range, one visibility
   per mission and predicate shared by every look (correlated revisits), every look missing at its class envelope
   (the worst geometry a class permits), random delays before legs (the gate judges each delayed leg at its new
   time), and simulated sites changing faster than the envelope the planner charges.

## Amendment 4 (before the preregistration): PX4 integration (I1)

1. **Cells.** A0, A1 and A5 x SightBound, B0 and B4 x 5 test missions (plan v2: 30). A mission flown in SIH takes
   about 2 minutes of wall time at 10 times real time in lockstep, so 270 missions would take about 9 hours of a
   single CPU runtime; I1 is a set of deterministic integration checks with no pooled safety rate, and 45 missions
   exercise every check, every attacker cell and every method.
2. **B4 in SIH** uses the decision B4 produced for the same test mission in notebook 05 (read from the model cache;
   the prompt is identical), so notebook 08 makes no model calls.
3. **Flight time.** PX4's flown legs take longer than the planning model's (acceleration, settling within the
   acceptance radius). In SIH the planner therefore plans with stretched durations: every task leg takes
   1.3 times its model duration plus 30 s, every check 1.3 times plus 10 s, and every transit 1.2 times. Horizons
   and charges follow from the stretched plan, so the slack is charged like any other horizon. The harness holds
   each task until its planned start, so evidence timed for the planned leg covers the flown leg. Whether every task
   leg's evidence stayed valid through its actual end is logged and reported.
4. **Restart.** Every SightBound mission in SIH writes both ledgers to disk after its second stop, drops them, reads
   them back with every signature checked, and replans; the next leg must pass the gate again.
5. **Simulator start.** A simulator that never leaves the ground (PX4 refuses to arm, or does not report ready) is
   stopped and started again, at most three starts per mission. This happens before any decision or charge; the
   number of starts is logged for every mission.

## Amendment 5 (before the preregistration): how B4's answers are read

1. **Finding, development data only.** In notebook 03 only 53.6% of B4's 1,050 attacked development answers were
   read as valid. The reader rejected a whole answer when one entry could not be acted on: 347 answers named a
   check on a place the site does not have (the model numbers places it was not given), and 137 could not be read
   as JSON, almost all because the model wrote the place id without quotes. The prompt itself shows the id as a bare
   placeholder (`"pid": <place id>`), so that error is ours, not the model's. A baseline that flies nothing on half
   its missions is not a fair comparison.
2. **Change.** B4's answer is now read entry by entry. A place id written without quotes is quoted first. A check on
   a place the site does not have or with an unknown procedure, a task the mission does not have, an unknown
   decision, a repeated task, or a fly decision with no usable candidate is dropped and counted; everything else is
   kept. An answer is invalid only when it holds no JSON object with a task list. The mission runner already ignored
   checks it could not fly, so the reader and the runner now agree. The prompt, the model and the cached answers are
   unchanged; no model call is repeated.
3. **Effect on the same development answers** (notebook 04, Stage 1c, from the cache): valid answers 99.6%
   (before 53.6%), 2.7 entries dropped per valid answer on average. Without enforcement, B4 now completes 4.6 to 8.5
   task value per mission instead of 1.3 to 3.9, and fails in 15% (A0) to 42% (A1) of missions instead of 1% to 8%;
   with enforcement, it completes 0.7 to 3.9 instead of 0.6 to 2.5, with failures at 0% to 0.7% in both readings.
   The strict reader is kept in the code (`parse_b4_strict`) and in notebook 03's reports.
4. **Test runs.** Notebooks 05 and 08 read every B4 answer with the new reader and record the dropped entries per
   answer.

## Amendment 6 (after the first study, development data only): tighter bounds and stronger stress

The first study's test results (notebooks 05 to 08 and 10) are final and unchanged. This amendment opens an extension
study with its own preregistration (`docs/preregistration_2.md`), its own calibration draw, its own test sites and its
own stress sites, all in namespaces never used before. Every decision below was taken on development data in
notebook 11.

1. **Where the risk goes (notebook 11, Stage 3; development sites, A0 and A1).** Every planner flies only the paired
   look: 100% of the checks of SightBound, B8r, B8 and B3. The sensing part of the charge (the class bound) is 39% of
   the risk SightBound spends at a 1% budget and 45% at a 5% budget, yet the paired bounds (0.24% to 0.66%) are 2.5 to
   5 times the true envelope miss rates (0.053% to 0.26%). The gap is statistical: 5,000 cases per class with the
   error allowance split evenly over 100 classes, most of which no planner uses.
2. **Usage-weighted calibration.** The same 500,000 calibration cases and the same delta = 0.05: the four paired
   classes get 80% of the cases (100,000 each) and 95% of delta (weighted Bonferroni, 0.2375 x delta each); the 96
   single-look classes share the rest (1,041 cases and 0.05 x delta / 96 each). All bounds still hold together with
   probability at least 1 - delta. On a development calibration draw the paired bounds fall to 0.065% to 0.29%; the
   single-look bounds rise (median 7.2% to 8.9%). On development sites (A0, A1, A5) SightBound's safe value rises by
   16.8% at a 1% budget, 15.2% at 2% and 3.0% at 5%, and B8r's by 24.4%, 14.5% and 5.0%; failure rates stay at or
   below 1.1% in every pilot cell.
3. **Stronger stress worlds.** The first study's stress worlds never reached the paired look (its misses are dominated
   by a common cause that a miss multiplier on single looks does not touch), so none could break the bound. The new
   worlds act on what SightBound relies on: a degraded sensor (every look's miss probability times 30, 100 or 300),
   camouflaged planted hazards (a planted hazard is missed with probability 0.1 or 0.3 by any look) and a check-aware
   adversary (after a look confirms a place, a hazard is placed there 20 to 120 s later with probability 0.05 or 0.2,
   for 900 s). All are outside assumptions A1 or A2.
4. **Fleet monitor and response (`src/monitor.py`).** Every 100 missions the monitor tests everything audited so far
   (the first study's 10% audit): one pooled sensing test (audited misses against the sum of their class bounds) and
   one change test per fact type (audited records that turned unsafe within their horizon against the charged
   expectation), with Poisson tails (valid upper bounds for sums of Bernoulli variables when x >= mu + 1) at a
   family-wise level of 0.01 per run; a third test of the incident count against Binomial(missions, alpha) only
   reports. After a sensing alarm every class bound is raised to the Clopper-Pearson upper limit of the pooled audited
   miss rate; after a change alarm the charged change envelope is raised to the Garwood upper limit of the alarmed
   type's audited rate. Development iterations, recorded here: a per-class test with a response limited to the alarmed
   class, then to its fact type, left failures above the budget after the alarm (camouflage at 0.3, 1% budget: 1.56%
   after the alarm), because the cause was not confined to one class; Chernoff tails detected a mild check-aware
   adversary too slowly. The pooled test, the sensor-wide response and Poisson tails were chosen on these grounds.
5. **Development stress results (notebook 11, Stage 5; 1,000 missions per run, A1, weighted pilot bounds).** No alarm
   without stress at either budget. At a 1% budget, open (no response) failure rates were 0.9%, 2.6% and 7.5% for the
   degraded sensor (x30, x100, x300), 4.7% and 14.3% for camouflage, and 2.4% and 9.7% for the check-aware adversary;
   with the response, no mission failed after the first alarm in any run that raised one, and safe value after the
   alarm fell to 0 to 1.5. At a 5% budget the degraded sensor at x30 stayed within the budget (2.4%); after the first
   alarm the response runs failed in 0% of missions except the strong check-aware adversary (2.5%, upper limit 3.6%);
   the mild check-aware adversary (7.0%) raised no alarm within 1,000 missions.
6. **Code.** The changes are additive (`config.py`, `calibrate.py`, `sensing.py`, `mission.py`, `runner.py`, new
   `monitor.py`): with no new stress setting every mission runs exactly as before, which notebook 11, Stage 2, checked
   by re-running two blocks of notebook 06 (600 missions) and finding them identical.

## Amendment 7 (after the extension study, development data only): the incident response

The results of the first study and of the extension study (notebooks 05 to 13) are final and unchanged. This amendment
opens a second round of the extension with its own preregistration (`docs/preregistration_3.md`) and its own stress
sites in a namespace never used before. Every decision below was taken on development sites (`sightbound-dev-2`) in
notebook 14.

1. **Why.** In notebook 13 the mild check-aware adversary at a 1% budget kept the failure rate at 1.9% for all 2,000
   missions. The audit tests never fired (a 10% audit sees too few of its changes), and the only alarm, the incident
   test, reported in block 11 but did not act.
2. **The incident response (`src/monitor.py`, `incident_response=True`).** An incident is a mission in which a leg ran
   on a false premise; its report names the place, so the fact type is known (assumption: every such mission is
   reported). At every look at which no audit response acted, the monitor tests the incidents since the last audit
   response against Binomial(missions, alpha) at level / T (when the charges hold, each mission fails with
   probability at most alpha, independently of the others). On an alarm, every fact type with incidents in that stretch
   gets the change envelope that would have covered them: the Garwood upper limit of its incidents over the declared
   horizon seconds of its confirmed checks in the same stretch, at the same level. The planner charges at least that
   for the type from the next block on, and the change test then expects what the planner charged. The audit tests
   and the audit response are those of amendment 6, at level 0.01; the incident test adds level 0.01, so a run
   without a fault sees any response with probability at most 0.02.
3. **Development iterations (notebook 14, Stage 4; 2,000 missions per run, A1, the usage-weighted bounds of notebook
   12).** (a) Starting the incident stretch again after every incident response left the degraded sensor at x300, 1%
   budget, at 0.58% after the first response (upper limit 0.96%); counting on until an audit response gave 0.16%
   (upper limit 0.41%) for the same safe value, so the stretch now starts again only after an audit response.
   (b) Raising every fact type to the largest incident scale contained the same worlds but left no task value after the
   response (0 against 0.91 to 0.92 with the per-type scale, 1% budget), so the response stays per type. (c) Limiting the audit
   change response to the alarmed fact type left the mild check-aware adversary at 2.0% after the response at a 1%
   budget (upper limit 2.8%), so the audit change response stays as in amendment 6. (d) With the audit tests switched
   off, the incident response alone met criteria (i) to (iii) of D7 on these sites, which shows it is a working second
   line, not a replacement for the audits.
4. **Development results of the full monitor (audit response plus incident response).** No alarm and no response
   without stress at either budget. Every world whose open failure rate lay above the budget got a response, and after
   it the 95% upper limit stayed at or below the budget in every run (0.16% to 2.1%). Against the audit response alone,
   at a 1% budget, the full monitor acted earlier in three worlds: whole-run failures fell from 1.55% to 0.50%
   (degraded sensor x300), 1.00% to 0.55% (camouflage 0.1) and 0.95% to 0.35% (strong check-aware adversary). Safe
   value after the response rose from 0 to 0.91 for the strong check-aware adversary and fell from 1.52 to 0.92 for the
   sensing worlds. At a 5% budget the full monitor matched the audit response except against the strong check-aware
   adversary, where whole-run failures fell from 4.15% to 1.00% and value after the response rose from 0.66 to 0.91.
   On these sites the audit tests caught the mild check-aware adversary themselves (block 7 at 1%, block 12 at 5%), so
   the incident response did not need to act there.
5. **Code.** The changes are additive (`config.py`, `planning.py`: a change scale per fact type; `runner.py`: a
   per-type scale for a block and, per mission, the fact types of its incidents and the horizon seconds of its
   confirmed checks; `monitor.py`; new `study3.py`). With the incident response off and no per-type scale, notebook 14,
   Stage 2, found two blocks of notebook 06 and two stress-2 runs of notebook 13 (missions and monitor decisions)
   identical.

## Amendment 8 (after notebook 15, development data only): the full monitor with a thin audit

The results of notebooks 05 to 15 are final and unchanged. This amendment adds one test of the frozen full monitor of
amendment 7 (`docs/preregistration_4.md`), on stress sites in a namespace never used before.

1. **Why.** In notebook 15 the audit tests caught every world that broke the budget, so the test never needed the
   incident response for the job it was built for: acting when the audits are too slow. Audits are ground-truth
   inspections and can be expensive, so a fleet may audit far fewer checks than 10 in 100.
2. **The change.** Only the audit share: 2 checks in 100 instead of 10 in 100 (`config.THIN_AUDIT_SHARE`), fixed as one
   fifth of the audit before any run and not tuned. The thinner audit keeps a subset of the same audit draws
   (`runner.Block.audit_share`). The monitor, its levels and both responses are those of amendment 7.
3. **Development check (notebook 16, Stage 4; development sites, 2,000 missions per run, A1, the usage-weighted bounds
   of notebook 12).** With the thin audit, the audit response alone never acted in four worlds that broke the budget
   (degraded sensor x100 at a 1% budget, 3.15% of missions failed; mild check-aware adversary at 1%, 2.4%, and at 5%,
   6.9%; strong check-aware adversary at 1%, 9.85%) and acted late in another (degraded sensor x300 at 1%: block 13,
   5.55% over the whole run). The full monitor responded in every world that broke the budget; after its first response
   the 95% upper limit stayed at or below the budget in every run (0.16% to 3.3%), and at a 1% budget no world ended
   above 1.1% over the whole run.
4. **Code.** Additive (`config.py`, `runner.py`, `monitor.py`, `study3.py`): with the default audit share every block
   key, mission and monitor decision is unchanged, which notebook 16, Stage 2, checks against notebooks 06 and 15.

## Amendment 9 (after notebook 18, development data only): recourse-first scheduling and the final study

1. **Why.** In the first test the local policy with reuse (B8r, the stronger variant of B8) kept more safe task value
   than SightBound under attackers A1 to A5 at a 10% budget (`reports/06_paired_all_cells.csv`). Two of those test
   missions (sites 262 and 2612, A1, 10%) were replayed to see why. Everything below was then designed on development
   sites only. The cause is the rule that picks the timing of a plan: of the feasible schedules of one task set the
   greedy planner kept the one with the lowest risk, which flies each check as late as it can. When a late check finds
   a planted hazard, no time is left to fly a substitute task.
2. **The change (`planner_greedy._build`, `config.SCHEDULE = "recourse"`).** Of the feasible schedules of the chosen
   task set, the planner keeps the one that starts every stop as early as it can, provided it fits the risk budget; if
   none does, it keeps the lowest-risk schedule as before. The objective order is now value, then recourse time, then
   risk, then energy. The gate, the ledger, the charges, Proposition 1 and Proposition 2 are untouched: the rule only
   picks among plans the checker already accepts. The rule before this amendment stays in the code as method
   `SB-risk` (`mission.run_method`), so "SB" in notebooks 02 to 18 is `SB-risk` from here on. B3 shares SightBound's
   planner and so takes the new rule too; B8, B8r and the reference baselines plan one leg at a time and are unchanged.
3. **Development record (notebook 19, Stage 3; 600 sites of `sightbound-dev-3`, seven attackers, four budgets, the
   usage-weighted bounds of notebook 12; 100,800 missions).** First action of a mission, median: 89 s after take-off
   with the new rule against 180.5 s with the old one (no attacker, 10% budget). Safe task value, new rule minus old:
   higher in all 24 cells with an attacker (+0.05 to +0.37; pooled over A1 to A6: +0.10, +0.13, +0.26 and +0.27 at
   budgets of 1%, 2%, 5% and 10%) and within noise without one (-0.04 to 0.00, |t| at most 1.5). Against B8r: the new
   rule is ahead in all 28 cells (+0.12 to +1.05, t at least 4.0); the old rule was behind B8r in the 10 cells A1 to A5
   at 5% and 10%. Missions that failed: 0.17%, 0.31%, 0.67% and 0.67% at the four budgets (old rule: 0.17%, 0.24%,
   0.43%, 0.43%); the risk spent never passed the budget and no mission was stranded.
4. **A variant that was tried and dropped.** Letting the early schedule use only a half or a quarter of the unspent
   budget (`RECOURSE_HEADROOM`) gave up the gain at a 1% budget (2.98 against 3.09, mean over A1 to A6) and was no
   better elsewhere, so the final rule uses the whole budget (headroom 1).
5. **Overlap, stated before the test.** Keeping slack so that a plan can recover is standard practice in robust and
   proactive scheduling. What is specific here is its use as an objective tier for evidence planning: the thing put
   early is the check, so that a contradicted check leaves time to verify and fly a substitute.
6. **New records per mission (`mission.Result`).** `first_action_s`, `n_checks_used` (checks that supported at least
   one task leg) and `n_checks_shared` (checks that supported two or more), and for every task leg the record that
   supported each fact it needed.
7. **Reuse break-even (a remark for the paper, `study5.break_even`).** Two uses of one fact a gap g apart cost
   `eps + lambda (g + d)` with one shared check and `2 eps + lambda d` with two, so sharing is cheaper exactly when
   `g < eps / lambda`: about 15 s for a pad, 35 s for a corridor, 141 s for a roof and 47 min for a cable with the
   paired look and the usage-weighted bounds.
8. **The final study (`docs/preregistration_5.md`).** Because the planner changed, the evaluation is flown again with
   the final planner on sites never used before: the test grid with the old rule as an ablation, a planning-level
   optimality check that saves the solver's status, the stress runs at both audit shares, the model layer and the PX4
   runs. The exact-planner missions of notebook 06 are not repeated: the exact planner minimises risk after value and
   has no recourse tier, so it is compared at the planning level only.
9. **Code.** `config.py`, `planner_greedy.py`, `mission.py`, `runner.py`, `px4_bridge.py` and the new `study5.py`;
   `tests/test_recourse.py`. An instance without a rule keeps the old one, so every earlier module and test is
   unchanged; notebook 19, Stage 2, checks that `SB-risk` reproduces missions of notebook 06 exactly.
