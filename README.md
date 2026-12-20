# sightbound-research

SightBound (working name): planning time-sensitive evidence checks for LLM drone agents. A drone flown by a language
model agent plans from site facts: operator briefings, notes from staff and memory of earlier flights. A fact can be
planted, or true when written and false by the time it is used. SightBound treats every onboard check as a
time-limited permission: a landing, descent or low pass runs only when its evidence covers the space it uses and stays
valid until the manoeuvre ends. A planner decides which checks to make, from where and when, reuses a check across tasks
only while it still covers them, and keeps the mission's total risk charge (sensing miss plus change before use) under
a budget alpha. One gate outside the language model is the only path to the flight controller.

## Layout
- `notebooks/` numbered, independently runnable; each ends with the standard commit cell
- `src/` shared modules; `config.py` holds every path, constant and seed namespace
- `reports/` result files written by the notebook that produced them
- `figures/` paper figures
- `docs/` the research plan (`plan_v2.md`), its amendments (`amendments.md`) and the design log
- `tests/` CPU tests (`python -m pytest -q tests`)

All sites, sensing and outcomes are synthetic. No physical drone is used; integration runs use PX4 SIH.

## License
MIT
