# PRB111 Fig. 3(a): explicit separate leads and full-window size scan

- id: CHG-20261130-prb111-leads
- status: accepted (historical implementation; see limits)
- date: 2026-11-30 (retrospective record; original work spans 2026-11-24 to 2026-11-25)
- owner: retrospective summary
- target: separate-lead model support, lead-specific clean validation, size-scan protocol, decisions/thresholds
- related_memory: MEM-20261130-separate-leads, MEM-20261130-size-rungs
- evidence: `/public/home/maxue/ucf/prb111-separate-leads/LOG.md`, `spec/decisions.json`, `reports/REPORT.md`, `reports/ledger.jsonl`

## Problem and scope

The paper's central region and semi-infinite leads differ in dispersion and Fermi energy. Treating the leads as an extension of the device would invalidate the clean `T = N_modes` identity and model the wrong contact. A size scan also needs a defined relation between the registered disorder window and each size rung.

This change applies to the PRB111 Fig. 3(a) anisotropic free-electron model with explicit separate leads. It is not a universal choice of isotropic lead mass or a prescription to scale L and W together in every finite-size study.

## Hypothesis and expected outcome

The CASE decisions document the selected modeling and validation strategy:

- encode the lead as a separate spec with explicit lead EF and interface coupling;
- treat clean transmission as a contact problem, checking `T <= min(N_lead,N_device)` and an independent Kwant backend rather than asserting the same-lead identity;
- register the plateau window and run each size rung over the declared window;
- increase ensemble size if the registered precision objective justifies the additional compute.

The historical decisions were made during the work. This retrospective record does not claim all were registered before the first exploration; inspect ledger event order for any specific decision.

## Changes recorded in the CASE

- Added/used `spec/leads.yaml` and `targets.leads.mode: separate` for the independent lead model.
- Used K1=NOT_APPLICABLE and K1b for the contact upper bound + backend agreement.
- D9 changed size scans from a single disorder point to a full registered window sweep; D10 increased nconf from 200 to 1200 and reran the main ensemble and all size rungs.
- The log documents solver resume refusals when model/solver fingerprints changed; old cached results were recomputed rather than reused.

The exact code diff is not bundled here; consult the relevant skill version and CASE ledger before reproducing implementation details.

## Verification and observed outcome

From `/public/home/maxue/ucf/prb111-separate-leads/reports/REPORT.md`:

- K1 is NOT_APPLICABLE because the lead differs; K1b and Q1 PASS, with `T <= min(N_lead,N_device)` and Kwant/RGF relative difference `1.76e-6`.
- Registered Fig. 3(a) delta_G is `0.3607` against `0.390` (7.5% relative difference); the plateau flatness gate passes and the size-window average converges. The paper-anchor tolerance passes.
- The report has 32 PASS and 6 NOT_APPLICABLE gates. T2/R2 are not applicable to this geometry/regime; this is not evidence that the universal diffusive/RMT comparison applies.
- The report and ledger preserve the run provenance. The report's model/lead assumptions (including isotropic lead mass) remain modeling decisions where the paper does not uniquely specify all interface details.

## Conclusion

Retain the separate-lead rule and contact-specific validation route as reusable workflow knowledge. The case shows that the implementation was checked against an independent backend and produced a paper-anchor result within the registered tolerance. It does not prove the unspecified lead parameter is unique, nor validate all separate-lead models.

## Follow-up

- For another separate-lead problem, derive lead parameters from the source where possible and preregister remaining choices.
- Keep K1 and K1b assumptions distinct; never widen a tolerance to force an identity that does not apply.
- Revalidate the exact current skill version before treating this CASE as a regression fixture.

## Revision history

- 2026-11-30: created retrospectively from CASE decisions, report, and ledger; scoped to the explicit-contact validation pattern.
