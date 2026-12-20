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
