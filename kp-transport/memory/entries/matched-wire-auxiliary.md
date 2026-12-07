# Mismatched paper contacts do not excuse omitting the quantisation validation figure

- id: MEM-20261203-matched-wire-auxiliary
- status: active
- applies_when: Normal-state transport CASE uses separate/mismatched leads and wire/subband checks or quantized_conductance.png are requested.
- evidence: kp-transport 2.2.0; work/matched-wire-auxiliary; PRB111 size-validation CASE results/wire.json and figure

The actual contact may reflect and need not satisfy T=N_modes; K1 stays NA and K1b remains its oracle. That does not justify suppressing all quantisation validation. Construct a copied auxiliary with the exact central H0/V, same L/W, boundary and g but matched central-material leads and aligned swept EF. Label auxiliary scope and preserve original contacts/spec. Record actual clean contact sweep separately, without enforcing integer plateaus on it.

B4/K3 certify the matched auxiliary; standard quantized_conductance.png shows auxiliary G(E), independent strip gN(E), and the actual contact sweep with distinct labels. F5 must require both wire standard PNGs when normal wire is enabled, even if task deliverables forgot the file; empty legacy contact arrays are missing data, not an exemption. Report/site must explain that auxiliary modes/steps are not the actual paper conductance.

Real example: auxiliary passed 17 step alignments and 7 modes at EF=.4 while actual clean contact transmission remained ~6.395, with K1b PASS. Original T5 FAIL remains: auxiliary quantisation neither establishes UCF nor resolves paper-curve mismatch. Full regression 257 passed. BdG normal staircase is inapplicable; use V1/Andreev validation instead.
