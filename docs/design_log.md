# Design log

Build notes that do not change the plan. Changes to plan v2 are recorded in `amendments.md`.

- Notebook 00 (20 December 2026): repository layout, commit tool, configuration, plan v2 and amendment 0. CPU, no model
  calls.
- Notebook 01 (20 December 2026): sites with time-varying truth, rule table and required predicates, signed evidence
  ledger, persisted risk ledger, gate, sensing model and procedure classes, calibration bounds and charges, reserve
  rule, independent truth scorer; the six gate regression cases and the stale-check case from the review as tests;
  development calibration. CPU, no model calls.
- Reading before notebook 02 (20 December 2026; plan v2, Section 12). AMV-Guard (arXiv 2610.31446; Wang, Wang,
  Zhang, Wu, Duan, Cai, Zheng): per candidate action it extracts premises, calibrates each premise's error belief,
  selects checks by bounded value of information under an episode budget, and proceeds, verifies or abstains; checks
  run at each commit just before the candidate executes, are not planned jointly across future actions, are not reused
  across candidates, and have no validity window. B8 takes exactly that shape. Shrote et al. (arXiv 2611.34915):
  rule-based revision of navigation authority on one Spot; no budget, no probabilistic bound, no expiry of evidence.
  SPARK (arXiv 2611.00344): corrective revisits in AirSim between episodes on a fixed revisit budget; static world,
  no bound, no adversary. Huang et al. (arXiv 2106.09127, ICRA 2021): interval risk bound with a dynamic risk budget
  allocated over a receding horizon by Boole's inequality; the budget is spent on motion risk, not on evidence with
  validity windows. Touch to Trust (arXiv 2612.27750) and AeroBelief (arXiv 2611.25568): no stated risk bound, no
  validity windows. Related and to cite: a team-wide risk budget for multi-robot planning (arXiv 2612.04167). Still
  to confirm before citing (plan v2, Section 12): Look Before You Sweep, the risk-sensitive orienteering paper, the
  SafeGate and MINJA author lists, and the DroneServer version and licence.
- Notebook 02 (20 December 2026): missions, check procedures, the shared integer planning instance, the plan checker
  (integer evaluation plus a replay through the real gate), greedy, CP-SAT and enumeration planners, the mission loop,
  baselines B3, B8 and B8r; the reuse fixture, CP-SAT against enumeration on tiny instances, the development pilot,
  risk needed per mission, a change-rate pilot, the solver benchmark and full missions with the exact planner. CPU,
  no model calls. Amendment 1 records the decisions.
- Notebook 03 (20 December 2026): attackers and note text, the language-model layer (prompts, parsers, cache,
  vLLM server), SightBound with the model's claims, B4 with and without enforcement, D3 on development data; the
  objective check and the G1 re-check behind amendment 2; G2; the model revision, vLLM version and prompt version
  frozen in `docs/frozen_llm.json`. GPU (one 7B model in 4 bits): about 11,000 extraction calls of about 600 tokens,
  most of them sharing a cached site prefix, and 1,950 B4 calls of about 1,500 tokens.
- Notebook 04 (20 December 2026): every source module, the preregistration and amendments 2 to 4 committed first
  (commit 04a), then held-out calibration, sensor validation, test-site summary and power (commit 04b). Before the
  notebook ran on Colab, its cells were executed once offline in a throwaway copy of the repository, to check that
  every cell runs. That copy also computed the calibration and the test-site summary. The preregistration text was
  final before that check, nothing from the copy was read for any decision, and the copy stays outside the
  repository and is deleted when the offline checks end. Offline checks
  of notebooks 05 to 08 use the development namespace only.
- PX4 harness, before the freeze (20 December 2026, development sites only). In offline runs the harness started a
  task leg as soon as the drone reached it, which could be earlier than the plan's start. A check timed by the plan to
  cover the leg's planned end then expired before the leg's actual end, and the gate refused the leg until the
  mission ran out (40 refusals on one development mission). The harness now holds each task until its planned start.
  The restart record now stores the record count, charge count and risk spent before and after the reload, and the
  I1 check requires them to match and the first low command after a restart to follow a fresh gate decision.
- Reading B4's answers, before the freeze (20 December 2026, development answers only). Notebook 03 found only 53.6%
  of B4's answers valid. The cached answers showed two causes: place ids written without quotes (the prompt shows the
  id as a bare placeholder) and checks on places the site does not have. Amendment 5 reads answers entry by entry;
  notebook 04, Stage 1c, measures both readers on the same cached answers.
- Notebooks 05, 06 and 07 (20 December 2026) ran at the same time on three Colab runtimes (05 on an L4 GPU after
  the A100 was not available; 06 and 07 on high-memory CPU runtimes) sharing the repository on Drive. Notebook 07
  committed first, and its commit (nb07) also carries `reports/05_notes_test.csv`, which notebook 05 had already
  written in its Stage 2; the file is notebook 05's output, unchanged by any later stage.
- Notebook 05 (20 December 2026): 43,915 note extractions and 7,800 B4 answers on an L4 GPU with the frozen model
  layer; B4's answers read as in amendment 5 (99.4% valid).
- Notebook 06 (20 December 2026): 629,000 greedy-grid missions with no software error, then the exact subset
  (900 missions with CP-SAT).
- Notebook 08 (20 December 2026): PX4 v1.16.0 SITL built on Colab in 128 s and kept on Drive; 45 SIH missions, each
  started once (no simulator restart was needed).
- Notebook 10 (20 December 2026): figures, tables and the numbers JSON, read only from committed reports. Figure
  layout in `src/paper_figures.py` was changed after the freeze (legend placement in Figs. 3, 4 and 9, three look
  types in Fig. 7, validity windows drawn in separate rows in Fig. 9); no analysis code changed.
- Extension study (20 December 2026, after the first study's results). Asked for tighter bounds and a stronger stress
  world. Notebook 11 works on development data only and found that every planner flies only the paired look while the
  calibration effort was spread evenly over 100 classes, and that the first study's stress worlds never reached the
  paired look. Amendment 6 records the decisions (usage-weighted calibration; degraded sensor, camouflaged hazards and a
  check-aware adversary; a fleet monitor with a response) and the development iterations of the monitor;
  `docs/preregistration_2.md` fixes the tests on fresh namespaces. The throwaway offline copy was recreated for the
  extension's offline checks and is deleted again when they end.
- Notebook 12 (20 December 2026): usage-weighted calibration on 500,000 cases in the new calibration namespace; the
  held-out validation put all 100 classes at or below their bounds; 3,000 test-2 sites summarised.
- Notebook 13 (20 December 2026): the test-2 grid (672,000 missions) and the stress-2 runs (8 worlds, budgets 1% and
  5%, monitor only and with response, 2,000 missions each) on a high-memory CPU runtime, as fixed in
  `docs/preregistration_2.md`. The throwaway offline copy was deleted when the run ended.
- Figures 11 and 12, after notebook 13 (20 December 2026). Layout only, drawn from the committed
  `reports/13_stress2.csv` and `reports/13_stress2_epochs.csv`: Fig. 11 no longer draws a "with response" bar for a
  run where no audit alarm came (it says so in the panel), and marks the runs with no task done after the alarm;
  Fig. 12 starts the response line at the first alarm (both runs share every draw before it), uses whole-number
  block ticks and names the budget in each panel title. No analysis code changed.
- Second extension round (20 December 2026, after notebook 13). Asked to close the gap that notebook 13 left: the mild
  check-aware adversary at a 1% budget stayed above the budget because the incident test only reported. Notebook 14
  works on development sites only; amendment 7 records the incident response, its development iterations and its
  development results; `docs/preregistration_3.md` fixes the stress-3 test on fresh sites. The throwaway offline copy
  was recreated for the offline checks of notebooks 14 and 15 and is deleted again when they end.
- Notebook 14 (20 December 2026): high-memory CPU runtime. Stage 2 found two blocks of notebook 06 and two stress-2
  runs of notebook 13 identical with the new code; the development record equalled the numbers amendment 7 quotes
  (112 runs).
- Notebook 15 (20 December 2026): the stress-3 runs (eight worlds, two budgets, three monitors, 2,000 missions each)
  on a high-memory CPU runtime, as fixed in `docs/preregistration_3.md`; the frozen files matched their hashes. The
  throwaway offline copy was deleted when the offline checks ended.
- Thin-audit test (20 December 2026, after notebook 15). Asked to keep going until the work is as strong as it can be.
  Notebook 15 never needed the incident response, because the audits caught every broken world. Amendment 8 and
  `docs/preregistration_4.md` test the same full monitor with 2 checks in 100 audited; notebook 16 runs the development
  check on development sites, commits the freeze (nb16a) and then flies the stress-4 sites (nb16b). The throwaway
  offline copy was recreated for its offline check and is deleted again when it ends.
- Notebook 16 (20 December 2026): high-memory CPU runtime. Stage 2 found two blocks of notebook 06 and two stress-3
  runs of notebook 15 identical with the new code; the development check equalled the numbers amendment 8 quotes
  (48 runs); freeze 4 committed (nb16a) before the stress-4 sites were flown (nb16b). The throwaway offline copy was
  deleted when the offline checks ended.
- Manuscript figures (20 December 2026). `src/paper_figures.py` gains four figures for the manuscript: the framework
  with the fleet layer, the fleet monitor, the failure-rate grid with the usage-weighted calibration and the held-out
  check of both calibrations. Notebook 17 draws them from committed reports only; no analysis code changed.
- Manuscript figures in the house style (20 December 2026). `src/ms_figures.py` redraws all 13 manuscript figures in
  the style of the series: numbered colour panels with icons and a key for Figs. 1 to 3, and one plot style for Figs. 4
  to 13 (SightBound always blue, the region within the budget shaded, dumbbells from the monitor-only run to the run
  after the first response, a square-root scale for failure rates). Every result figure reads the same committed
  reports as before (`13_c6.csv`, `04_sensor_validation.csv`, `12_sensor_validation_w.csv`, `06_claims.json`,
  `06_values.csv`, `13_values2.csv`, `06_note_cost.csv`, `15_stress3*.csv`, `16_stress4.csv`, `08_px4_events.csv.gz`);
  no number changed and no experiment was rerun. Figures are RGB PNGs at 600 dpi or more at their printed width, with
  lettering of 8 pt or more in Arial or Liberation Sans; Figs. 6 and 7 are now placed at 5.6 in and 6.3 in so their
  keys sit beside the plot. Notebook 18 draws them into `figures/ms2_fig01` to `ms2_fig13` and adds
  `tests/test_ms_figures.py`; `src/paper_figures.py` is unchanged.
- Recourse-first scheduling and the final study (23 December 2026, after a full review of the manuscript). The review
  found B8r ahead of SightBound under A1 to A5 at a 10% budget in the first test. Replaying two of those missions
  showed late checks leaving no time for a substitute task. Amendment 9 changes the schedule rule of the greedy planner
  (development sites only: 600 sites of `sightbound-dev-3`), keeps the old rule as `SB-risk`, and adds per-mission
  records of reuse and first action. `docs/preregistration_5.md` fixes the final study on fresh sites: test grid,
  optimality check with solver status, stress at both audit shares, model layer and PX4. Notebook 19 delivers the
  code, checks that `SB-risk` reproduces notebook 06, writes the development record and commits the freeze. The
  throwaway offline copy was recreated for the offline checks and is deleted again when they end.
- Notebooks 19 to 23 (23 December 2026): notebook 19 on a high-memory CPU runtime found five blocks of notebook 06
  identical with the new code (`SB-risk`, B8r, B5) and the development record equal to the numbers amendment 9 quotes;
  freeze 5 committed (nb19) before any test-3 site existed. Notebook 20 flew the 797,000 missions of the test-3 grid
  with no software error (nb20a) and then the planning-level optimality check (nb20b); notebook 21 flew the stress-5
  and stress-6 runs; notebook 22 ran the model layer on a GPU and notebook 23 the PX4 missions. Notebooks 20 to 23
  shared the repository on Drive on separate runtimes: the commit nb20a also carries `reports/22_notes_test.csv`,
  which notebook 22 had already written in its Stage 2 and no later stage changes. The throwaway offline copy was
  deleted when the offline checks ended.
- Manuscript figures of the final study (23 December 2026). `src/ms_figures.py` gains `fig_recourse` (two timelines of
  one mission: checks as late as possible against checks as early as possible), `fig_recourse_gain` (the paired gain
  from early checks by attacker and budget) and `make_all_v3`, which draws Figs. 1 to 15 from the reports of notebooks
  19 to 23 into `figures/ms3_fig01` to `ms3_fig15`; `fig_tighter_bounds` takes the methods to draw. `make_all` and the
  figures of notebook 18 are unchanged. Notebook 24 also writes `results/numbers_5.json` and adds
  `tests/test_ms_figures_v3.py`.
