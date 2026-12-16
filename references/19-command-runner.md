# Command entry point

Use the executable at the skill root or install its symlink in a directory on PATH.

## Check the environment

```bash
kp-transport doctor
kp-transport doctor --api
```

The second command makes one short request to the configured primary model. Neither command prints the API key. Dependencies, selected interpreter and configured model names are included in the JSON result.

## Run a prepared paper CASE

```bash
kp-transport run --root /path/to/CASE --context sources/review.md
kp-transport run --root /path/to/CASE --context sources/review.md --detach
kp-transport status --root /path/to/CASE --json
```

The inputs in spec/ must be complete and task.json must be ready. The runner checks these inputs before requesting decisions. An optional review context must be an archived text artifact inside the CASE. Source/design and every numerical stage use the configured decision model and existing pipeline allowlist. Model decisions are never executed as shell code.

Calling run again resumes the same frozen CASE. Completed phases require a sealed execution and matching output hashes. An ensemble is reused only after validating its immutable records. A consumed or stale decision is replaced with a new decision. Changed registered physics requires a new CASE. Pending publication journals are recovered before execution. Existing live producers are protected by kernel leases.

The default target is report. This includes the task's size study, applicable predictions, anchors, posthoc web replay and final report. Both report admission and frozen task completion must accept before the runner returns COMPLETE. Scientific refusals remain visible. Incomplete outputs cannot become successful phases solely from a zero process exit code.

## Inspect a completed prefix

```bash
kp-transport run --root /path/to/CASE --until stats --json
kp-transport status --root /path/to/CASE --verify --json
```

The first command stops at the named phase. TARGET_REACHED certifies that prefix only. It does not certify the full study. A fully cached prefix can be inspected while a later producer is active. That path writes no CASE artifacts and starts no numerical jobs. The second command verifies the published baseline ensemble against its immutable records.

## Resource and recovery defaults

New numerical stages use at most four processes, each with one BLAS thread. The registered budget must request jobs=4 to enable staged parallel execution. Budget and historical costs remain in the shared account. The new template's cumulative paper cap is 500 CPUh. These defaults never reset an older CASE account.

The workflow has a persistent 24-hour deadline. Restarting it retains the original start time. A signal interruption leaves completed samples and invocation receipts available for recovery. The run state is stored in runs/workflow/state.json, with final checks in runs/workflow/final-audits.json. Detached calls return a process ID and log path with STARTING. Use status to inspect subsequent execution.

The default model output ceiling is 32768 tokens. An explicit --max-tokens value is respected. Authentication/configuration failures are reported without switching the primary scientific model.

## Exit results

| Exit | State | Meaning |
|---|---|---|
| 0 | COMPLETE | Report admission and frozen task completion both accepted |
| 0 | TARGET_REACHED | The requested prefix is verified |
| 0 | STARTING | A detached controller was launched |
| 1 | EXECUTION_FAILED | A stage crashed or its required output was not sealed |
| 2 | REPORT_REJECTED | Report produced, final acceptance refused |
| 2 | PREREQUISITE_REJECTED | An upstream sealed check prevents downstream measurement |
| 3 | BUSY | An existing producer or controller owns the CASE |
| 4 | BLOCKED_INPUT / BLOCKED_ENV | Invalid inputs or unavailable runtime/configuration |
| 5 | REVIEW_REQUIRED | The decision model requested a scientific/specification correction |
| 130 | INTERRUPTED | Interrupted execution, evidence retained |

## Draft creation

```bash
kp-transport init --root /path/to/new-CASE
```

This creates an editable template with DRAFT status. It does not infer a material or authorize computation. Supply the actual paper model, sources and acquisition evidence before run.
