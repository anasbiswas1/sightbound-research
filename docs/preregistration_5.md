# Preregistration 5: the final study with recourse-first scheduling

## 1. Status

Written after notebook 18 and after the development record of notebook 19 (amendment 9), which used development sites
only. Committed by notebook 19 before any test-3, stress-5 or stress-6 site exists. Earlier results are unchanged;
this study replaces them as the evaluation of the final method.

## 2. Frozen versions

`reports/19_prereg5_versions.json` records the hash of every source file, of this document, of the equal-allocation
bounds (`reports/04_calibration.csv`) and of the usage-weighted bounds (`reports/12_calibration_w.csv`). The method is
SightBound with the planner of amendment 9 (`config.SCHEDULE = "recourse"`, headroom 1). The calibration, the gate, the
fleet monitor (amendments 7 and 8) and the model layer (`docs/frozen_llm.json`) are those already frozen.

## 3. Data (namespaces never used before)

- **Test-3 sites** (`sightbound-test-3`): sites 0 to 2,999 (reference baselines: 0 to 999; model layer and PX4: 0 to
  599 and 0 to 4).
- **Stress-5 and stress-6 sites** (`sightbound-stress-5`, `sightbound-stress-6`): missions 0 to 1,999 each.
- **Bounds:** the usage-weighted class bounds (main grid and every side study) and the equal-allocation bounds
  (calibration comparison only).

## 4. Runs

- **Main grid (notebook 20).** Attackers A0 to A6 x budgets {1%, 2%, 5%, 10%} x methods {SB, SB-risk, B3, B5, B8, B8r}
  x 3,000 sites, and the reference baselines {B0, B1, B2, B6, B7} x 1,000 sites: 644,000 missions.
- **Calibration comparison.** SB with the equal-allocation bounds on the same 28 cells: 84,000 missions.
- **Side studies at a 5% budget.** Rate of site change (static, slow; SB, B8, B8r; no attacker): 18,000. Sensitivity
  (k = 1 and 10 under A1 for SB and B8; operator error for SB): 15,000. Clean replays (A1 to A6; SB, B8): 36,000.
  Total with the above: 797,000 missions.
- **Planning-level optimality check.** Take-off instances of test-3 sites 0 to 99 under A0, A1 and A5 at a 5% budget
  (300 instances): the greedy plan and the CP-SAT plan (10 s limit, 2 workers), with the solver's status saved.
- **Stress (notebook 21).** As in preregistrations 3 and 4: SB, attacker A1, budgets {1%, 5%}, eight worlds, three
  monitors (open, audit, full), 2,000 missions each; stress-5 with 10 checks in 100 audited and stress-6 with 2 in 100.
  192,000 missions.
- **Model layer (notebook 22, GPU).** Test-3 sites 0 to 599 under A0 to A6 with the frozen model: note extraction, SB
  with the model's readings, B4 with and without enforcement, at a 5% budget, and the clean replays for D3.
- **PX4 (notebook 23).** Test-3 sites 0 to 4 under A0, A1 and A5 with SB, B0 and B4 in PX4 v1.16.0 SIH.

## 5. Endpoints and decision rules

Tests are one-sided paired t tests on sites at the 5% level; families are corrected with Holm's method.

- **C8 (the budget holds, primary).** For SB in each of the 28 cells the three-way rule of the first preregistration
  on the share of missions that failed; the claim holds if every cell supports it (intersection-union).
- **C9 (recourse-first against lowest-risk scheduling, primary).** SB against SB-risk in safe task value, pooled over
  A1 to A6 (site means), at budgets of 5% and 10%. Budgets of 1% and 2% and the cells without an attacker are reported.
- **C10 (against the local policy with reuse, primary).** SB against B8r at each of the four budgets, without an
  attacker and pooled over A1 to A6 (eight tests).
- **C11 (against checking just before use).** SB against B8 at a 5% budget without an attacker, by rate of site change
  (static, slow, fast). The same against B8r is reported.
- **C12 (usage-weighted against equal calibration).** SB with the weighted bounds against SB with the equal bounds,
  without an attacker, at budgets of 1% and 2%. Pooled attacker cells are reported.
- **C13, C14 (references).** SB against B3 (fixed risk shares) and B5 (refuse untrusted facts) at 5% without an
  attacker.
- **Descriptive, with every cell reported:** safe value, failures and risk spent per method and cell; SB against B8r
  and B8 per cell; value lost per planted note; stranded missions; checks used and shared; first action; planning time.
- **O1 (optimality check, descriptive).** Instances proven optimal; among them, instances where the greedy value
  equals the optimum and the mean gap; among all instances with a solver plan, how often the greedy value is at least
  the solver's.
- **D11 and D12 (stress, descriptive with stated criteria).** Criteria (i) to (iii) of D7 (`preregistration_3.md`)
  for the full monitor on stress-5 (D11) and on stress-6 (D12); the audit response alone is judged for reference.
- **L1 (model layer, descriptive).** Extraction quality; safe value of SB with the model's readings against SB with
  template readings and against B4 on the same missions; B4 without enforcement: missions over budget and failed.
  D3 as in the first preregistration.
- **I2 (PX4).** The checks of I1 (amendment 4) on the new missions.

## 6. Errors, timeouts and stopping

As in the first study: every listed mission is run; no interim analysis and no early stopping; a mission that raises
an error is rerun once and a persistent error is reported with its id.

## 7. What would count against

C8 failing in any cell; C9 or C10 not holding; any D11 or D12 criterion not met. Each is reported as found.
