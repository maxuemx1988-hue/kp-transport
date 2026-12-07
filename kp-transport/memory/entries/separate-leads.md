# Treat a different lead as part of the device model

- id: MEM-20261130-separate-leads
- status: active
- topics: leads, clean-limit, independent-backend, boundary-conditions
- applies_when: The lead has a different dispersion, material parameter, or Fermi energy from the central region; the interface is therefore a contact rather than a continuation of the device.
- last_reviewed: 2026-11-30

## Experience

When leads are separate from the central region, the identity `T = g*N_modes(device)` does not apply. Check the applicable transmission upper bound `T <= min(N_lead,N_device)` and independently cross-check the solver/backend; do not weaken or reinterpret the same-lead identity to accommodate a contact.

## How to use

Declare lead mode, lead Hamiltonian, lead Fermi energy, and interface coupling in the CASE spec before production. Route the clean-limit check through the contact-specific gate (K1b in the current skill) and require the independent backend result. Report contact transparency separately from the same-lead mode-count identity. If lead parameters are uncertain in the paper, record the modeling choice and its basis as a decision, then assess sensitivity without moving registered anchors after seeing results.

## Evidence

- `/public/home/maxue/ucf/prb111-separate-leads/spec/model.yaml` and `spec/leads.yaml`: center and lead are separately specified; lead EF is 0.6 eV while center EF is 0.4 eV.
- `/public/home/maxue/ucf/prb111-separate-leads/spec/decisions.json#D3-leads`, `#D7-lead-model`, `#D8-anchor-scope`: record why a separate lead is used, the unresolved isotropic mass choice, and why the same-lead identity anchor is replaced by the contact-specific check in a fresh CASE.
- `/public/home/maxue/ucf/prb111-separate-leads/reports/REPORT.md` sections 2-3: K1 is NOT_APPLICABLE; K1b and Q1 PASS; `T=6.395235`, upper bound 7, Kwant/RGF relative difference `1.76e-6`.
- `/public/home/maxue/ucf/prb111-separate-leads/reports/ledger.jsonl`: append-only run provenance; report records 32 PASS and 6 NOT_APPLICABLE gates.

## Limits and counterexamples

- This validates the implemented separate-lead check for this model and parameterization; it does not validate every lead interface or establish that the paper uniquely determines all lead parameters.
- The report has six NOT_APPLICABLE gates, including the diffusive-regime/RMT applicability checks; the numerical comparison must be described with those limits.
- Do not apply K1b to same-material continuation leads where K1's identity assumptions hold; retain the appropriate gate for each boundary-condition model.

## Revision history

- 2026-11-30: created from the PRB111 separate-lead spec, decisions, report, and ledger. Status active for the explicitly stated separate-lead condition.
