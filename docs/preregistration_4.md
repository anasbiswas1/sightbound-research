# Preregistration 4: the full monitor with a thin audit

## 1. Status

Written after the stress-3 test (notebook 15, `docs/preregistration_3.md`) and after the development check of
notebook 16 (amendment 8), which used development sites only. Committed by notebook 16 (commit nb16a) before any
stress-4 site exists. Nothing earlier is changed.

## 2. Frozen versions

`reports/16_prereg4_versions.json` records the hash of every source file, of this document and of
`reports/12_calibration_w.csv`. The monitor is the full monitor of amendment 7, unchanged.

## 3. Data (a namespace never used before)

- **Stress-4 sites** (`sightbound-stress-4`): missions 0 to 1,999.
- **Bounds:** the usage-weighted class bounds of `reports/12_calibration_w.csv`.
- **Audit:** 2 checks in 100 (`config.THIN_AUDIT_SHARE`).

## 4. Runs

SightBound, attacker A1, budgets alpha in {0.01, 0.05}, the eight worlds of amendment 6, each flown as one sequence of
2,000 missions with the monitor looking every 100 missions, three times: open (the monitor only reports), audit (the
audit response of amendment 6) and full (the full monitor of amendment 7). 2 x 8 x 3 x 2,000 = 96,000 missions (runs
share every mission up to their first response).

## 5. Endpoints and decision rules

- **D9 (the full monitor with a thin audit, descriptive with stated criteria).** Criteria (i) to (iii) of D7
  (`docs/preregistration_3.md`), applied to the full runs. Each is reported as met or not met; none is repaired after
  the fact.
- **D10 (what the audit response alone does with a thin audit, descriptive).** The audit runs judged by criteria (ii)
  and (iii) for reference; for every world and budget, the whole-run failure rate and safe value of the three
  monitors and the block of the first response.

## 6. Errors, timeouts and stopping

As in the first study: every listed mission is run; no interim analysis and no early stopping; a mission that raises
an error is rerun once and a persistent error is reported with its id.

## 7. What would count against

Any D9 criterion not met. It is reported as found.
