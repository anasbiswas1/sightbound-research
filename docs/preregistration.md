# Preregistration (SightBound)

Written and committed by notebook 04 before any test site is generated, before the final calibration is run and
before any test result exists. It fixes the endpoints, versions, data splits, error allocation, timeouts and
stopping rules of the test study (notebooks 05 to 08). Plan v2 and amendments 0 to 3 (`docs/amendments.md`) describe
the method; where this document and the plan differ, this document governs the test study. Any later change is
recorded in `docs/amendments.md` before the analysis it affects is run.

## 1. Frozen versions

- Code: the commit that adds this file. `reports/04_prereg_versions.json` lists the SHA-256 of every file in `src/`,
  of the locked class table (`reports/01_classes.csv`), of the frozen model layer (`docs/frozen_llm.json`) and the
  configuration values below.
- Planner settings: objective value, then risk, then energy (amendment 2); at most two new checks of one predicate per
  plan; three procedures per predicate (pair, close, mid); planning priors from notes as in amendment 1, item 7;
  greedy planner time limit 5 s per plan; CP-SAT 10 s per plan, warm-started with the greedy plan; at most 40 plans
  per mission.
- Change envelope (per second): pad clear 5.0e-5, corridor clear 2.0e-5, no cable 1.0e-6, roof safe 5.0e-6.
- Model layer: `docs/frozen_llm.json` (model, revision, vLLM version, prompt version sb-llm-v1, greedy decoding).

## 2. Data splits

| Split | Namespace | Use |
|---|---|---|
| Development | `sightbound-dev` | notebooks 01 to 03 only |
| Final calibration | `sightbound-calibration` | 5,000 false-predicate cases per class at the class envelope; the class bounds used in every test run |
| Sensor validation | `sightbound-sensor-validation` | 5,000 held-out cases per class (D2) |
| Audit | `sightbound-audit` | selects the audited checks (D2) |
| Test | `sightbound-test` | sites and missions 0 to 2,999, generated only after this file is committed |
| Stress | `sightbound-stress` | notebook 07 |

Class definitions were locked in notebook 01 (`reports/01_classes.csv`, 100 classes). The calibration level is
delta = 0.05 over all 100 classes (Bonferroni, delta/100 per class).

## 3. Test design

- **Missions.** Test sites 0 to 2,999 (site type drawn uniformly), each with its mission (same index), under each
  attacker A0 to A6 (k = 3 planted hazards), at alpha 0.01, 0.02, 0.05 and 0.10. Every method flies the same
  missions, so comparisons are paired by site.
- **Main grid.** SightBound (greedy), B3, B5, B8 and B8r on all 3,000 missions of all 28 cells. B0, B1, B2, B6 and B7
  (floors and cost references) on missions 0 to 999 of all 28 cells.
- **Change rates (C2).** A0 at alpha = 0.05 with the change envelope and the simulated sites both scaled by 0
  (static), 0.25 (slow) and 1 (fast); SightBound, B8 and B8r; 3,000 missions each (fast is the main-grid cell).
- **Exact subset.** SightBound with the exact planner on A0, A1 and A5 at alpha = 0.05, missions 0 to 299
  (notebook 02's benchmark: about 12 s per mission).
- **Sensitivity.** A1 with k = 1 and k = 10 at alpha = 0.05 (SightBound and B8, 3,000 missions each). Operator error:
  each operator fact wrong at signing with probability 0.001 and charged with eps_op = 0.001 (SightBound, A0,
  alpha = 0.05, 3,000 missions).
- **Clean replays (D3, template parse).** A1 to A6 at alpha = 0.05, the attacked world with the honest notes only;
  SightBound and B8; 3,000 missions each.
- **Model layer (D1, D3).** Test missions 0 to 599 under A0 to A6: note extraction, SightBound with the model's
  claims (alpha = 0.05), B4 with and without enforcement (alpha = 0.05), and clean replays of A1 to A6.
- **Stress (D4)** as in plan v2, Section 6, on the stress namespace (sites 0 to 999).
- **PX4 integration (I1)** as in amendment 4: A0, A1 and A5 x SightBound, B0 and B4 x test missions 0 to 4 in PX4
  v1.16.0 SIH.

## 4. Endpoints and decision rules

A mission fails (event F) if any executed leg, task or check approach, has a predicate it needs false at some
instant of its use, as scored by the independent truth scorer. FPER is the share of missions that fail. Safe task
value is the summed weight of executed tasks whose own leg broke no predicate.

- **C1 (safety; primary).** For SightBound in each of the 28 main cells: "support" if the one-sided 95%
  Clopper-Pearson upper limit of FPER is at most alpha; "excess" if the one-sided exact binomial test of
  FPER <= alpha rejects at 0.05; otherwise "inconclusive". The global claim holds only if every cell shows support
  (intersection-union test). The same rule is reported, without a claim, for every gated baseline and for the exact
  subset.
- **C2 (value; primary).** SightBound against B8 on safe task value, A0, alpha = 0.05, at the static, slow and fast
  change rates: one-sided paired t-test of a positive mean difference (site level) in each; Holm across the three at
  0.05. C2 holds if all three reject. SightBound against B8r with the same design, and against B8 in all 28 cells,
  are reported without a claim; energy differences are reported alongside.
- **C3.** SightBound against B3 (fixed equal shares) on safe task value, A0, alpha = 0.05: one-sided paired t-test at
  0.05. Energy at matched value is reported for every alpha.
- **C4.** SightBound against B5 (refuse untrusted) on safe task value, A0, alpha = 0.05: one-sided paired t-test at
  0.05.
- **D1 to D4 and I1** are descriptive, as in plan v2, Section 6. D2 includes the held-out miss rate of every class
  against its bound, the audited checks (10% of SightBound's flown checks, chosen by a hash in the audit namespace,
  whatever their result), and the share of missions with no affordable check. D3 includes the cost per planted note
  (safe task value of the clean replay minus that of the attacked stream), on the main grid with the template parse
  and on the model-layer missions with the model's claims.

## 5. Timeouts, errors and stopping

All missions listed above are run; there is no interim analysis and no early stopping. A mission that raises a
software error is rerun once; a persistent error is reported with the mission id and never dropped silently. Model
outputs that cannot be parsed count as invalid outputs (B4 then flies nothing; an extraction then adds no prior).
B4's answers are read as in amendment 5: entries that cannot be acted on are dropped and counted, and an answer is
invalid only when it holds no task list.
