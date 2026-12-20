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
