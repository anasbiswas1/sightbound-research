# Preregistration 3: the incident response (extension study, second round)

## 1. Status

Written after the extension study's test results (notebook 13, `docs/preregistration_2.md`) and after the
development runs of notebook 14 (amendment 7), which used development sites only. Committed by notebook 14 (commit
nb14) before any stress-3 site exists. The results of the first study and of the extension study are not changed by
anything here.

## 2. Frozen versions

`reports/14_prereg3_versions.json` records the hash of every source file, of this document and of
`reports/12_calibration_w.csv` (the usage-weighted bounds of the extension study, used unchanged). The model layer is
not used. With no per-type change scale and the incident response off, every mission and every monitor decision runs
exactly as in notebook 13 (notebook 14, Stage 2).

## 3. Data (a namespace never used before)

- **Stress-3 sites** (`sightbound-stress-3`): missions 0 to 1,999.
- **Bounds:** the usage-weighted class bounds of `reports/12_calibration_w.csv`.

## 4. Runs

SightBound, attacker A1, budgets alpha in {0.01, 0.05}, the eight worlds of amendment 6 (none; degraded sensor x30,
x100, x300; camouflaged planted hazards 0.1, 0.3; check-aware adversary 0.05, 0.2). Each world and budget is flown as
one sequence of 2,000 missions with the monitor looking every 100 missions (`src/monitor.py`, level 0.01 for the
audit tests and level 0.01 for the incident test), three times:

- **open**: the monitor only reports;
- **audit**: the audit response of amendment 6;
- **full**: the audit response plus the incident response of amendment 7 (`study3.VARIANTS`).

2 x 8 x 3 x 2,000 = 96,000 missions (runs share every mission up to their first response).

## 5. Endpoints and decision rules

- **D7 (the full monitor, descriptive with stated criteria).** For the full monitor: (i) in the world without stress,
  at either budget, no audit alarm, no incident alarm and no response; (ii) every world and budget whose open failure
  rate has a one-sided 95% Clopper-Pearson lower limit above the budget gets a response (audit or incident) within its
  2,000 missions; (iii) in every full run whose response acted, the one-sided 95% Clopper-Pearson upper limit of the
  failure rate after the first response is at or below the budget. Each criterion is reported as met or not met; none
  is repaired after the fact.
- **D8 (what the incident response adds, descriptive).** For each world and budget, the whole-run failure rate and
  safe value of the open, audit and full runs, and the safe value after the first response of the audit and full
  runs. The audit runs are also judged by criteria (ii) and (iii), for reference.

## 6. Errors, timeouts and stopping

As in the first study: every listed mission is run; no interim analysis and no early stopping; a mission that raises
an error is rerun once and a persistent error is reported with its id.

## 7. What would count against

Any D7 criterion not met. It is reported as found.
