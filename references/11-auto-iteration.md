# Agent-driven automatic correction and iteration

## Who executes

The active agent follows this protocol automatically during a kp-transport task.
It investigates, proposes bounded repairs, runs tools and verifies them; `iterate.py`
archives state/evidence. The CLI is not a model runner or a background daemon.
Do not stop at a red report if a cheap, authorized discriminator or software fix
is available. Do not ask for permission for routine reversible implementation
repairs within the requested task. Scientific input/registration decisions remain
subject to the original CASE rules and the user's explicit authorization.

## Task loop

1. Retrieve relevant long-term memory (default `~/RSI/kp-transport/memory/INDEX.md`,
   if available). Verify applicability and paper evidence; memory is not authority.
2. Run current `audit.py --json --no-write`; read relevant results/spec/ledger and
   original paper. Before freezing copied inputs, reconcile all dependent fields:
   actual device L/W and label, plateau.geometry/window/basis/operation, size rungs,
   source citations/units/g, and budget measurement geometry. A correct hash only
   proves unchanged bytes, not correct initial metadata. `register.py` and G3 share
   deterministic geometry/window checks, but source/operation/budget applicability
   still require agent review. Do not inspect only the already-red gates.
   Classify each issue: software defect, configuration mismatch, environment,
   missing evidence/budget, or possible physical disagreement.
3. Run `iterate.py --root CASE enter` at task entry and after a failed audit.
   It automatically starts a session for reached FAIL/BLOCKED gates (or a report
   with missing evidence), leaves routine pipeline progress alone, and never
   silently reopens a stopped session. Default limits: three proposed rounds, two
   consecutive no-progress/reverted rounds. Also obey the CASE compute budget.
4. Before changing anything, archive a single testable hypothesis, expected
   effect, cheap discriminator, affected scope, rollback and evidence pointers.
   Root cause is a hypothesis until the discriminator supports it.
5. Run the cheapest decisive experiment through `iterate.py run --timeout SECONDS
   -- executable args...`. Commands are direct argv (no implicit shell), chosen by
   the agent within task authorization, not read from a note. It captures stdout,
   stderr, elapsed time, timeout and exit code in a ledger-pinned JSON artifact.
   If supported, make the smallest coherent repair in an isolated CASE/worktree/
   branch. Related implementation and test files may change together. The archive
   snapshots CASE spec and skill source/tests/docs/templates and automatically
   computes the complete before/after diff for that declared capture scope.
6. Run targeted tests and relevant regression; physical producer/statistics/gate
   changes also need independent analytic/backend checks and handling of stale
   results. Record changed numerical values with sources; scientific outputs
   must still be generated through the pipeline, never edited by hand.
7. End the round with the observed effect, attribution confidence, verification,
   remaining limitations, retained/reverted action and fresh audit snapshot.
   New sessions require machine-captured execution before end; `improved` also
   requires a successful check for the current source snapshot, not a pre-edit
   test. This records execution, not scientific truth or test adequacy. Exact
   duplicate hypothesis/discriminator/evidence/source attempts are refused across
   sessions; present genuinely new evidence rather than replaying the same round.
   If the hypothesis fails, revert only your own change and record the rejection.
8. Repeat on new evidence, within limits. Stop on one of the conditions below,
   archive the conclusion, generate REPORT.md, then audit the generated report.
   If that audit exposes a new software/report defect, open a bounded continuation
   session rather than claiming completion. Update memory after verified lessons.

## Stops and what they mean

| reason | Use when | Required final explanation |
|---|---|---|
| `expected` | Required evidence and gates PASS/NA | What expectations were checked, where evidence is stored |
| `within_tolerance` | Same plus comparison lies within previously registered tolerances | Exact anchor/operation, uncertainty and registered tolerance; never invent a new tolerance |
| `cannot_attribute` | Plausible causes remain, available cheap discriminators exhausted | Tested/rejected hypotheses, remaining alternatives, cheapest next experiment |
| `no_progress` | Repeated rounds produce no useful evidence or repair | What was attempted, reverted and why another identical run would not help |
| `budget_exhausted` | Iteration/compute/time budget is reached or gate refuses more compute | Missing evidence and cost/conditions of a future run |
| `needs_scientific_decision` | Resolving it requires a change to scientific commitments or source interpretation | Proposed options, source conflict and exact decision needed |

Stopping is not admission. FAIL/INCOMPLETE remain visible. An acceptable discrepancy
can be described only under a preregistered tolerance or an explicit user decision;
it cannot be implemented by silently changing the acceptance criterion. A theory
outside its domain is NA with reasons, not evidence of agreement or falsification.
The CLI refuses `expected/within_tolerance` with any unresolved gate, including
report-stage gates. A narrower deliverable can still be described as partially
supported in the conclusion while the overall CASE remains refused.

## Forbidden shortcuts

- Do not tune `g`, geometry, Hamiltonian, symmetry, anchors, window, thresholds or
  budgets to chase PASS. Establish changes from paper/independent evidence;
  registered inputs requiring change go into a fresh CASE, preserving old history.
- A source ambiguity needing scientific judgment is a stopping reason unless
  already resolved by the user's authorization or decisive independent evidence.
- Do not modify gate semantics or the sole test oracle to validate the same patch.
  Add an independent regression/discriminator and document the contract change.
- Do not overwrite production artifacts with pilot/local script data, restamp
  stale results, edit ledger history, or rewrite a rejected hypothesis as a prediction.
- No indiscriminate rollback (`git reset --hard`, deletion of user work). Preserve
  failed attempts and their evidence. No infinite retries or background waits.

## Archival commands

`iterate.py` stores events in the existing CASE `reports/ledger.jsonl`; evidence
copies go into `reports/iterations/` with sha256 links. No second ledger or gate
registry is introduced. The caller runs experiments separately and captures logs;
the archive CLI never executes commands from a JSON note. New schema sessions use
`run` to capture explicit commands. Maximum eight commands per round and one hour
of captured wall time per session (each command at most one hour); these caps are
independent of and do not replace registered physical compute limits. Interrupted
commands leave the round open, so F4 remains INCOMPLETE; diagnose and capture a
retry or failure before closing. The runner is not a sandbox and cannot authorize
commands or police external side effects.

```bash
S=~/.pi/agent/skills/kp-transport/scripts
python3 "$S/iterate.py" --root "$CASE" start --max-rounds 3 --no-progress-limit 2
python3 "$S/iterate.py" --root "$CASE" begin --note proposal.json
# Run discriminator, then scoped repair; capture post-edit checks:
python3 "$S/iterate.py" --root "$CASE" run --timeout 60 -- python3 -m pytest /path/to/tests -q
python3 "$S/iterate.py" --root "$CASE" end --note outcome.json --outcome improved
python3 "$S/report.py" --root "$CASE" --no-figures
python3 "$S/audit.py" --root "$CASE" --target report
python3 "$S/iterate.py" --root "$CASE" stop --reason cannot_attribute --note conclusion.json
python3 "$S/report.py" --root "$CASE" --no-figures
python3 "$S/audit.py" --root "$CASE" --target report
```

Proposal JSON required fields (nonempty strings except `evidence` list):

```json
{"problem":"blocker and scope", "hypothesis":"one falsifiable cause",
 "expected_effect":"observable change", "discriminator":"cheap command/experiment",
 "scope":"files/behavior affected", "rollback":"how to undo only this patch",
 "evidence":["results/stats.json#...", "paper page/equation"]}
```

Outcome JSON required text fields: `action`, `observation`, `verification`,
`attribution`, `limitations`. Include commands/exit codes and evidence pointers;
`improved` means a useful repair/discriminator result, not necessarily more green
lights. Auto-diff may be empty for a diagnosis-only round, with reason in action.
Legacy sessions remain readable with supplied diff/log files, explicitly labelled
as self-reported execution; new sessions cannot substitute a handmade log.

Conclusion JSON required text fields: `conclusion`, `basis`, `remaining`,
`next_action`. State the verified result, uncertainty, scope and why iteration
stops. Do not paste hidden internal deliberation: archive concise, auditable
hypotheses, experiments and conclusions.

`report.py` automatically appends the iteration history (including rejected and
unfinished attempts). Process text is registered as ledger-derived text in
`numbers.json`; it is explicitly separated from measured physics. References to
physical numbers must still identify their result artifacts. Editing an archived
evidence file causes report rendering/status verification to fail. F4 checks archive
hashes, command references, auto-diff against snapshots and session completion;
report admission requires F4 PASS/NA. Reports remain generatable with open-session
warnings for diagnosis, but are not accepted. F4's INCOMPLETE caused only by the
current open session can be closed by `stop`; all other successful-stop conditions
are still checked. Re-audit the final report after closing.
