# Preregistration 2: tighter bounds and stronger stress (extension study)

## 1. Status

Written after the first study's test results (notebooks 05 to 08 and 10, `docs/preregistration.md`) and after the
development runs of notebook 11 (amendment 6). Committed by notebook 12 (commit nb12a) before any calibration case,
held-out validation case, test site or stress site of the extension exists. The first study's claims, data and
reports are not changed by anything here.

## 2. Frozen versions

`reports/12_prereg2_versions.json` records the hash of every source file, of this document and of
`reports/04_calibration.csv` (the uniform bounds of the first study, used here as the comparison). The model layer is
not used. With no new stress setting, every mission runs exactly as in the first study (notebook 11, Stage 2).

## 3. Data (namespaces never used before)

- **Usage-weighted calibration** (`sightbound-calibration-w`): `calibrate.weighted_allocation`, 100,000 cases on each
  of the 4 paired classes and 1,041 on each of the 96 single-look classes; delta = 0.05 split 0.95 / 4 to each paired
  class and 0.05 / 96 to each single-look class; one-sided Clopper-Pearson limits at those levels
  (`reports/12_calibration_w.csv`).
- **Held-out validation** (`sightbound-sensor-validation-w`): the same allocation, a fresh draw
  (`reports/12_sensor_validation_w.csv`).
- **Test-2 sites** (`sightbound-test-2`): 3,000 sites and missions.
- **Stress-2 sites** (`sightbound-stress-2`): missions 0 to 1,999.

## 4. Test-2 grid

Methods SightBound (SB), B3, B8 and B8r; two sets of class bounds, uniform (`reports/04_calibration.csv`) and
usage-weighted (`reports/12_calibration_w.csv`); budgets alpha in {0.01, 0.02, 0.05, 0.10}; attackers A0 to A6;
missions 0 to 2,999 of each cell. 4 x 2 x 4 x 7 x 3,000 = 672,000 missions, greedy planner, as in the first study.

## 5. Endpoints and decision rules

- **C5 (tighter bounds add value).** For SightBound under A0, safe task value with usage-weighted bounds is higher than
  with uniform bounds at alpha = 0.01 and at alpha = 0.02: paired one-sided t-test over the 3,000 missions of each
  budget, Holm across the two budgets at 0.05. C5 holds if both are rejected.
- **C6 (the bound still holds).** For SightBound with usage-weighted bounds, the failure (false-premise execution) rate
  is judged in each of the 28 attacker x budget cells by the first study's three-way rule (Section 4 of
  `docs/preregistration.md`); C6 holds if no cell is "excess" and the global intersection-union test supports it.
- **C7 (against the strongest baseline).** With usage-weighted bounds for both, SightBound's safe value is higher than
  B8r's at alpha = 0.01 under A0: paired one-sided t-test, 0.05.
- **D6 (held-out validation, descriptive).** Number of classes whose held-out miss rate is at or below the weighted
  bound.
- **D5 (stress-2 and the monitor, descriptive with stated criteria).** SightBound with usage-weighted bounds, attacker
  A1, budgets 0.01 and 0.05, worlds: none; degraded sensor x30, x100, x300; camouflaged planted hazards 0.1, 0.3;
  check-aware adversary 0.05, 0.2 (amendment 6). Each world and budget is flown as one sequence of 2,000 missions
  with the monitor looking every 100 missions (`src/monitor.py`, level 0.01), once without and once with the response.
  Reported: whole-run failure rate, first audit alarm, first incident alarm, failure rate and safe value after the first
  response with the one-sided 95% Clopper-Pearson upper limit. Criteria: (i) no alarm of any kind in the world without
  stress, at either budget; (ii) every run whose open failure rate has a 95% lower limit above the budget raises an
  alarm (audit or incident) within its 2,000 missions; (iii) in every response run whose response acted, the 95% upper
  limit of the failure rate after the first response is at or below the budget. Each criterion is reported as met or
  not met; none is repaired after the fact.

## 6. Errors, timeouts and stopping

As in the first study: every listed mission is run; no interim analysis and no early stopping; a mission that raises
an error is rerun once and a persistent error is reported with its id.

## 7. What would count against

C5 not rejected at either budget; any "excess" cell for C6; C7 not rejected; any D5 criterion not met. Each is
reported as found.
