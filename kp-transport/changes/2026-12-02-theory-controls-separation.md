# Separate analytic theory controls from paper numerical anchors

- id: CHG-20261202-theory-controls-separation
- status: accepted (new registration rule; frozen historical CASEs preserved)
- version: kp-transport 2.0.0
- target: `scripts/register.py`, `scripts/init.py`, `templates/spec/{anchors,theory_controls}.json`, `references/02-spec-format.md`, `references/07-rmt-ucf.md`, `references/12-task-acceptance-provenance.md`
- validation: full skill suite 245 passed; targeted contract/flow/new-gate suite 57 passed

## Decision

A pure analytic/RMT number is not a paper-side numerical result and cannot be the
registered expectation for an individual paper CASE. In particular,

`var(G)=2/(15 beta)`, `beta=1`, `sqrt(2/15)=0.3651 e^2/h`

is a Lee-Stone/GOE theory control, not a Liu2014 printed value or figure readout.
It must not be represented as `ucf_goe` in `spec/anchors.json`.

## Repair

- New `spec/anchors.json` accepts only `kind: paper` and `kind: algorithmic`.
  `kind: theory` is rejected during registration with an explicit migration message.
- New `spec/theory_controls.json` template holds analytic controls. Each item requires
  `kind: theory`, numeric `expect`, `source`, `derivation`, and can retain a diagnostic
  `definition`/`role`.
- Registration freezes `theory_controls_sha` alongside the other preregistered inputs.
  Changing it after registration requires a fresh CASE.
- Documentation now states that theory controls are diagnostic only: they cannot be
  paper AGREE/DISAGREE, cannot count as a paper claim, and cannot alone complete a task.
- Existing frozen CASEs containing theory anchors are not rewritten. `liu2014-agNR-g4`
  remains historical evidence and needs a fresh migration CASE if the control should be
  represented under the new schema; its scientific numbers and ledger are untouched.

## Boundary

This round does not yet render/compare `theory_controls.json` through a new report gate;
it only enforces the registration semantics and preserves the control file for the
future diagnostic renderer. Paper anchors still require source quote/locator/from_claim
or explicit figure/table extraction evidence.
