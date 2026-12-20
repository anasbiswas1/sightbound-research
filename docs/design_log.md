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
