"""Agent-driven correction archive: start -> begin -> end -> stop.

The agent reasons and chooses repairs; this module captures explicit command
execution, snapshots/diffs, fresh audits and bounded archival for REPORT.md.
It never chooses scientific changes or executes commands embedded in a note.
The command runner is not a sandbox: callers remain responsible for authorization.
"""
from __future__ import annotations

import argparse
import json
import shutil
import difflib
import os
import signal
import subprocess
import time
from pathlib import Path

import checks
import ledger
from common import Ctx, PASS, NA, jload, sha_file, sha_obj

REASONS = ("expected", "within_tolerance", "cannot_attribute", "no_progress",
           "budget_exhausted", "needs_scientific_decision")


def events(ctx):
    return [e for e in ledger.entries(ctx) if e["kind"].startswith("iteration_")]


def state(ctx):
    es = events(ctx)
    starts = [e for e in es if e["kind"] == "iteration_start"]
    if not starts:
        return None
    start = starts[-1]
    es = [e for e in es if e["n"] >= start["n"]]
    begins = [e for e in es if e["kind"] == "iteration_begin"]
    ends = [e for e in es if e["kind"] == "iteration_end"]
    stopped = next((e for e in reversed(es) if e["kind"] == "iteration_stop"), None)
    ended = {e["begin_n"] for e in ends}
    pending = next((e for e in reversed(begins) if e["n"] not in ended), None)
    return dict(start=start, begins=begins, ends=ends, stopped=stopped, pending=pending)


def _audit(ctx):
    res = checks.run_all(ctx)
    return {"stage": res["stage"], "counts": res["counts"],
            "gates": [{k: g.get(k) for k in ("code", "stage", "status", "detail")} for g in res["gates"]]}


def _fingerprints(ctx):
    from common import HERE
    return {"spec": {str(p.relative_to(ctx.root)): sha_file(p)
                     for p in sorted(ctx.spec_dir.rglob("*")) if p.is_file()},
            "scripts": {p.name: sha_file(p) for p in sorted(HERE.glob("*.py"))}}


def _evidence(ctx, source, label):
    """Copy evidence under a unique immutable path; ledger pins its content hash."""
    src = Path(source).expanduser().resolve()
    if not src.is_file():
        raise ValueError(f"evidence missing: {src}")
    dest = ctx.reports_dir / "iterations" / f"event-{len(ledger.entries(ctx))}-{label}{src.suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as out, src.open("rb") as inp:
        shutil.copyfileobj(inp, out)
    return {"path": str(dest.relative_to(ctx.root)), "sha256": sha_file(dest)}


def _load_note(path, fields):
    note = jload(path)
    if not isinstance(note, dict):
        raise ValueError("note must be a JSON object")
    for field in fields:
        if not isinstance(note.get(field), str) or not note[field].strip():
            raise ValueError(f"note requires nonempty text field: {field}")
    return note


def _sources(ctx):
    from common import SKILL_DIR
    files = {"case/" + str(p.relative_to(ctx.root)): p.read_text(encoding="utf-8")
             for p in ctx.spec_dir.rglob("*") if p.is_file()}
    for folder in ("scripts", "tests", "references", "templates"):
        for p in (SKILL_DIR / folder).rglob("*"):
            if p.is_file() and p.suffix in (".py", ".md", ".json", ".yaml") and "__pycache__" not in p.parts:
                files["skill/" + str(p.relative_to(SKILL_DIR))] = p.read_text(encoding="utf-8")
    for name in ("SKILL.md", "VERSION"):
        p = SKILL_DIR / name
        if p.exists():
            files["skill/" + name] = p.read_text(encoding="utf-8")
    return files


def _store(ctx, label, data):
    path = ctx.reports_dir / "iterations" / f"event-{len(ledger.entries(ctx))}-{label}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    return {"path": str(path.relative_to(ctx.root)), "sha256": sha_file(path)}


def _tree_hashes(root, folders=('spec','build','results','reports','figures')):
    found={}
    for folder in folders:
        base=Path(root)/folder
        if not base.exists():continue
        for path in sorted(base.rglob('*')):
            if path.is_file():found[str(path.relative_to(root))]=sha_file(path)
    return found


def run_command(ctx, argv, timeout=60, diagnostic=None):
    st = _active(ctx)
    if not st["pending"]:
        raise ValueError("begin a round before running a command")
    if not argv or timeout <= 0 or timeout > 3600:
        raise ValueError("supply argv and timeout in (0, 3600] seconds")
    executions = [e for e in events(ctx) if e["kind"] == "iteration_command"
                  and e["begin_n"] == st["pending"]["n"]]
    if len(executions) >= 8:
        raise ValueError("command limit reached for this round")
    used = sum(e.get("elapsed_s", 0) for e in events(ctx)
               if e["kind"] == "iteration_command" and e["n"] > st["start"]["n"])
    if used >= 3600:
        raise ValueError("session command-time budget exhausted")
    timeout = min(timeout, 3600 - used)
    import pipeline
    import assurance
    diagnostic = assurance.enabled(ctx, 'diagnostics') if diagnostic is None else diagnostic
    execution_root = ctx.root
    diagnostic_ref = {}
    if not diagnostic and st['pending'].get('diagnostic_schema'):
        if not any(e['kind']=='iteration_assessment' and e.get('begin_n')==st['pending']['n'] for e in events(ctx)):
            raise ValueError('review the captured diagnostic assessment before production verification')
    if diagnostic:
        if not st['pending'].get('diagnostic_schema'):
            raise ValueError('register a structured diagnostic plan before diagnostic execution')
        for item in st['pending']['diagnostic_inputs']:
            source=ctx.root/item['path']
            snapshot=ctx.root/item['snapshot']['path']
            same=source.is_file() and (sha_file(source)==item['sha256'] or
                item['path']=='reports/ledger.jsonl' and source.read_bytes().startswith(snapshot.read_bytes()))
            if not same:
                raise ValueError('diagnostic inputs changed since proposal; register a new diagnosis')
        import uuid
        execution_root = ctx.runs_dir / 'diagnostics' / ('diagnostic-' + uuid.uuid4().hex)
        execution_root.mkdir(parents=True)
        for folder in ('spec', 'build', 'results', 'sources', 'reports', 'runs/ensembles', 'runs/executions'):
            if (ctx.root / folder).exists():
                shutil.copytree(ctx.root / folder, execution_root / folder)
        # Copy only pinned outputs of prior experiments. Copying the diagnostics
        # directory into its own new child recurses and duplicates old histories.
        for previous in events(ctx):
            if previous['kind']!='iteration_command' or not previous.get('diagnostic_only'):
                continue
            relative=Path(previous['execution_root'])
            original=(ctx.root/relative).resolve()
            if relative.is_absolute() or '..' in relative.parts or (ctx.runs_dir/'diagnostics').resolve() not in original.parents:
                raise ValueError('prior diagnostic path escaped CASE')
            (execution_root/relative).mkdir(parents=True,exist_ok=True)
            artifact=jload(ctx.root/previous['artifact']['path'])
            for name,digest in artifact.get('output_hashes',{}).items():
                source=(original/name).resolve()
                if original not in source.parents or not source.is_file() or sha_file(source)!=digest:
                    raise ValueError('prior diagnostic output missing or changed: '+name)
                target=execution_root/relative/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,target)
        diagnostic_ref = {'diagnostic_only': True, 'execution_root':str(execution_root.relative_to(ctx.root)),
                          'input_snapshot': st['pending']['diagnostic_inputs']}
    production_before = _tree_hashes(ctx.root) if diagnostic else {}
    before_outputs = {name: sha_file(ctx.root / name) for name in pipeline.OUTPUTS.values()
                      if (ctx.root / name).is_file()}
    t0 = time.monotonic()
    timed_out = False
    execution_receipt={}
    try:
        execution_env = dict(os.environ, KP_ITERATION_BEGIN=str(st['pending']['n']))
        if diagnostic:
            execution_env.update(KP_DIAGNOSTIC_ONLY='1', KP_ROOT=str(execution_root),
                                 KP_PRODUCTION_ROOT=str(ctx.root))
        import run_control
        with run_control.lease(ctx.root,'iteration-command') as fd:
            captured=run_control.supervised(ctx.root,argv,cwd=execution_root,env=execution_env,
                                            timeout=timeout,lease_fd=fd)
        stdout,stderr=captured['stdout'].encode(),captured['stderr'].encode()
        code,timed_out=captured['returncode'],captured['timed_out']
        execution_receipt={'execution_receipt':captured['receipt'],
                           'execution_receipt_sha256':captured['receipt_sha256'],
                           'process_state':captured['state']}
    except OSError as exc:
        stdout, stderr, code = b"", str(exc).encode(), 127
    changed_outputs = {name: sha_file(ctx.root / name) for name in pipeline.OUTPUTS.values()
                       if (ctx.root / name).is_file()
                       and before_outputs.get(name) != sha_file(ctx.root / name)}
    if diagnostic:
        production_after = _tree_hashes(ctx.root)
        diagnostic_ref['production_mutations'] = {
            name:{'before':production_before.get(name),'after':production_after.get(name)}
            for name in sorted(set(production_before)|set(production_after))
            if production_before.get(name)!=production_after.get(name)}
        diagnostic_ref['output_hashes'] = {str(p.relative_to(execution_root)):sha_file(p)
            for p in execution_root.rglob('*') if p.is_file() and p.parts[-1] != 'ledger.jsonl'
            and not p.relative_to(execution_root).as_posix().startswith('runs/diagnostics/')}
    record = {**execution_receipt, **diagnostic_ref, "source_hash": sha_obj(_sources(ctx)), "outputs": changed_outputs,
              "argv": argv, "cwd": str(execution_root), "timeout_s": timeout,
              "elapsed_s": time.monotonic() - t0, "returncode": code,
              "timed_out": timed_out, "stdout": stdout.decode("utf-8", "replace"),
              "stderr": stderr.decode("utf-8", "replace")}
    ref = _store(ctx, "command", record)
    return ledger.append(ctx, "iteration_command", {"begin_n": st["pending"]["n"],
        "artifact": ref, **execution_receipt, **diagnostic_ref, **{k: record[k] for k in ("argv", "returncode", "timed_out", "elapsed_s", "source_hash", "outputs")},

        "audit": _audit(ctx)})


def archive_status(ctx):
    try:
        verify(ctx)
        st = state(ctx)
        if st and not st["stopped"]:
            return "INCOMPLETE", "iteration session or round still open", {}
        return PASS, "iteration evidence verified; no open session", {}
    except (ValueError, OSError, KeyError) as exc:
        return "FAIL", str(exc), {}


def start(ctx, max_rounds=3, no_progress_limit=2, web_validation_sha256=None):
    if max_rounds < 1 or no_progress_limit < 1:
        raise ValueError("limits must be positive integers")
    verify(ctx)
    st = state(ctx)
    if st and not st["stopped"]:
        raise ValueError("an iteration session is already active")
    return ledger.append(ctx, "iteration_start", {"schema": 2, "web_validation_sha256": web_validation_sha256, "max_rounds": max_rounds,
        "no_progress_limit": no_progress_limit, "fingerprints": _fingerprints(ctx),
        "audit": _audit(ctx)})


def enter(ctx):
    """Task entry: inspect first, automatically start only on reached failures.

    An explicitly stopped session is never silently reopened.
    """
    verify(ctx)
    snapshot = _audit(ctx)
    st = state(ctx)
    mismatch = __import__('web_validation').iteration_evidence(ctx)
    if st and mismatch and st['start'].get('web_validation_sha256') != mismatch['result_sha256']:
        linked = [e for e in events(ctx) if e['kind']=='iteration_validation_link' and
                  e.get('session_n')==st['start']['n'] and e.get('web_validation_sha256')==mismatch['result_sha256']]
        if not linked:
            ledger.append(ctx,'iteration_validation_link',{'session_n':st['start']['n'],
                'web_validation_sha256':mismatch['result_sha256'], 'after_stop':bool(st['stopped']), 'audit':snapshot})
    if st and st["stopped"]:
        return {"action": "report_stop", "reason": st["stopped"]["reason"]}
    if st:
        return {"action": "finish_round" if st["pending"] else "propose_or_stop"}
    stage = snapshot["stage"]
    reached = [g for g in snapshot["gates"] if g.get("stage") in checks.STAGES and
               checks.STAGES.index(g["stage"]) <= checks.STAGES.index(stage)]
    blockers = [g for g in reached if g["status"] in ("FAIL", "BLOCKED_ENV") or
                (stage == "report" and g["status"] == "INCOMPLETE")]
    mismatch = __import__('web_validation').iteration_evidence(ctx)
    if mismatch and not any(g['code']=='W2' for g in blockers):
        blockers.append({'code':'W2'})
    if not blockers:
        return {"action": "continue_pipeline"}
    event = start(ctx, web_validation_sha256=mismatch['result_sha256'] if mismatch else None)
    return {"action": "propose_or_stop", "session_n": event["n"],
            "blockers": [g["code"] for g in blockers]}


def auto_exit_code(result):
    return 0 if result.get('action') in {
        'task_complete', 'continue_pipeline', 'proposal_archived', 'finish_round'
    } else 1


def _evidence_summary(value, depth=0):
    """Bound large result arrays while retaining scalar verdicts/parameters."""
    if depth >= 5 and isinstance(value, (dict, list)):
        return {"omitted": True, "count": len(value)}
    if isinstance(value, dict):
        summary = {k: _evidence_summary(v, depth + 1) for k, v in list(value.items())[:40]}
        if len(value) > 40:
            summary["_omitted_keys"] = len(value) - 40
        return summary
    if isinstance(value, list):
        if len(value) > 12:
            return {"count": len(value), "head": [_evidence_summary(v, depth + 1) for v in value[:6]],
                    "tail": [_evidence_summary(v, depth + 1) for v in value[-3:]], "truncated": True}
        return [_evidence_summary(v, depth + 1) for v in value]
    return value[:1500] + " [truncated]" if isinstance(value, str) and len(value) > 1500 else value


def auto(ctx, config_path=None, work_root=None):
    """Enter/resume RSI and request exactly one bounded proposal when blocked.

    Model output is archived as a proposal only. This function never executes
    suggested edits or commands; the calling agent must inspect and act on it.
    """
    # A frozen task that already satisfies its own contract needs no diagnosis, even
    # if unrelated report-stage gates are still INCOMPLETE.
    import task_contract
    mismatch = __import__('web_validation').iteration_evidence(ctx)
    if not mismatch and task_contract.completion(ctx, _audit(ctx))[0]:
        return {"action": "task_complete", "model_called": False}
    result = enter(ctx)
    if result.get('action')=='report_stop' and __import__('fullflow').configured(ctx):
        takeover=__import__('fullflow').maybe_restart(ctx,config_path=config_path)
        if takeover.get('action')!='no_model2_rerun':return takeover
    if result.get("action") != "propose_or_stop":
        return {**result, "model_called": False}
    st = state(ctx)
    if not st or st["stopped"] or st["pending"]:
        return {**result, "model_called": False}
    if len(st["begins"]) >= st["start"].get("max_rounds", 3):
        return {**result, "action": "stop_required", "model_called": False,
                "reason": "round budget exhausted"}
    from common import SKILL_DIR
    import model_call
    try:
        config = model_call.load_config(Path(config_path or model_call.DEFAULT_CONFIG).expanduser())
    except model_call.ModelError as exc:
        return {**result, "action": "blocked_env", "model_called": False,
                "reason": str(exc)}
    audit = _audit(ctx)
    evidence = []
    evidence_payload = {}
    for name in ("reports/gates.json", "spec/model.yaml", "spec/task.json",
                 "spec/anchors.json", "spec/plateau.json", "spec/extracted.json", "spec/sizes.json",
                 "results/clean.json", "results/ensemble.json", "results/stats.json",
                 "results/scaling.json", "results/size_diagnostics.json",
                 "results/predict.json", "reports/ledger.jsonl"):
        path = ctx.root / name
        if path.is_file():
            evidence.append(name)
            try:
                if name.endswith('.json'):
                    value = jload(path)
                elif name.endswith('.jsonl'):
                    value = ledger.entries(ctx)[-8:]
                else:
                    import yaml
                    value = yaml.safe_load(path.read_text(encoding="utf-8"))
                summary = _evidence_summary(value)
                if len(json.dumps(summary, ensure_ascii=False)) > 12000:
                    summary = {"truncated": True, "preview": json.dumps(summary, ensure_ascii=False)[:11500]}
                evidence_payload[name] = {"sha256": sha_file(path), "summary": summary}
            except (OSError, ValueError):
                evidence_payload[name] = {"status": "unreadable"}
    if mismatch:
        evidence.append('results/web-validation.json')
        evidence_payload['web_validation_diagnosis'] = mismatch
    protocol = (SKILL_DIR / "references/11-auto-iteration.md").read_text(encoding="utf-8")
    history = [{"kind": e["kind"], "round": e.get("round"),
                "outcome": e.get("outcome"), "reason": e.get("reason"),
                "note": e.get("note")}
               for e in events(ctx) if e["kind"] in {"iteration_begin", "iteration_end", "iteration_stop"}]
    import assurance
    if assurance.enabled(ctx, 'diagnostics'):
        diagnostic_protocol = (' Include diagnostic={schema:1,symptom,affected_gate,experiment,limitations,'
            'hypotheses:[{id,cause,predicted_observation}, ...]} with at least two competing causes.')
    else:
        diagnostic_protocol = ''
    messages = [{"role": "system", "content": (
        "You are kp-transport RSI diagnostician. Return one concise JSON object with "
        "fields problem,hypothesis,expected_effect,discriminator,scope,rollback,evidence. "
        "Propose a falsifiable diagnosis/experiment, never execute code or change scientific commitments. "
        "Do not reveal secrets or hidden reasoning. " + diagnostic_protocol + " Follow this protocol:\\n" + protocol)},
        {"role": "user", "content": json.dumps({"case": str(ctx.root), "audit": audit,
            "blockers": result.get("blockers", []), "history": history,
            "evidence_refs": evidence, "evidence": evidence_payload,
            "task": jload(ctx.spec("task.json"), {})},
            ensure_ascii=False)}]
    work_root = Path(work_root or Path.home() / "RSI/kp-transport/work").expanduser()
    session_id = st["start"]["n"]
    session_dir = work_root / (ctx.root.name + "-" + sha_obj(str(ctx.root))[:12] + f"-session-{session_id}")
    session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(session_dir, 0o700)
    messages_path = session_dir / "messages.json"
    state_path = session_dir / "model-state.json"
    messages_path.write_text(json.dumps(messages, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(messages_path, 0o600)
    model_state = model_call.load_state(state_path, config)
    def validate_proposal(content):
        proposal = json.loads(content)
        fields = ('problem', 'hypothesis', 'expected_effect', 'discriminator', 'scope', 'rollback')
        if not isinstance(proposal, dict) or any(not isinstance(proposal.get(k), str)
                                               or not proposal[k].strip() for k in fields):
            raise ValueError('incomplete iteration proposal')
        if assurance.enabled(ctx, 'diagnostics'):
            __import__('diagnostics').validate_plan(proposal.get('diagnostic'))
    try:
        response = model_call.call_model(messages, config, model_state,
                                         response_validator=validate_proposal)
    except model_call.ModelError as exc:
        model_call.save_state(state_path, model_state)
        return {**result, "action": "model_error", "model_called": True,
                "reason": str(exc)}
    model_call.save_state(state_path, model_state)
    try:
        proposal = json.loads(response["content"])
    except (ValueError, TypeError):
        return {**result, "action": "invalid_proposal", "model_called": True,
                "model": response["model"], "content": response.get("content", "")}
    required = ("problem", "hypothesis", "expected_effect", "discriminator", "scope", "rollback")
    if not isinstance(proposal, dict) or any(not isinstance(proposal.get(k), str) or not proposal[k].strip() for k in required):
        return {**result, "action": "invalid_proposal", "model_called": True,
                "model": response["model"], "content": response.get("content", "")}
    proposal["evidence"] = evidence
    proposal["model"] = response["model"]
    proposal['fallback_active'] = response.get('fallback_active', False)
    proposal['model_attempts'] = model_state.get('attempts', [])
    proposal_path = session_dir / "proposal.json"
    proposal_path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(proposal_path, 0o600)
    event = begin(ctx, proposal_path)
    return {**result, "action": "proposal_archived", "model_called": True,
            "model": response["model"], "begin_n": event["n"],
            "proposal": event["artifact"]}


def _active(ctx):
    verify(ctx)
    st = state(ctx)
    if not st or st["stopped"]:
        raise ValueError("no active session: run start first")
    return st


def begin(ctx, note_path):
    st = _active(ctx)
    if st["pending"]:
        raise ValueError("close the pending round with end first")
    if len(st["begins"]) >= st["start"]["max_rounds"]:
        raise ValueError("round budget exhausted: stop and report")
    tail = 0
    for e in reversed(st["ends"]):
        if e["outcome"] in ("no_progress", "reverted"):
            tail += 1
        else:
            break
    if tail >= st["start"]["no_progress_limit"]:
        raise ValueError("no-progress limit reached: stop and report")
    note = _load_note(note_path, ("problem", "hypothesis", "expected_effect", "discriminator", "scope", "rollback"))
    if not isinstance(note.get("evidence"), list) or not note["evidence"]:
        raise ValueError("proposal requires evidence references")
    import assurance, diagnostics
    diagnostic_fields = {}
    if assurance.enabled(ctx, 'diagnostics') or note.get('diagnostic'):
        diagnostics.validate_plan(note.get('diagnostic'))
        diagnostic_inputs = diagnostics.inputs(ctx, note['evidence'])
        for index, ref in enumerate(diagnostic_inputs):
            ref['snapshot'] = _evidence(ctx, ctx.root/ref['path'], f'input-{index}')
        diagnostic_fields = {'diagnostic_schema':1, 'diagnostic_inputs':diagnostic_inputs}
    signature = sha_obj({k: note[k] for k in ("problem", "hypothesis", "discriminator", "evidence")})
    evidence_hashes = {}
    for ref in note["evidence"]:
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError("each evidence reference must be nonempty text")
        path = Path(ref.split("#", 1)[0]).expanduser()
        path = path if path.is_absolute() else ctx.root / path
        if path.is_file():
            evidence_hashes[ref] = sha_file(path)
    source_hash = sha_obj({"sources": _sources(ctx), "evidence": evidence_hashes})
    for prior in events(ctx):
        if prior["kind"] == "iteration_begin" and prior.get("signature") == signature and prior.get("source_hash") == source_hash:
            raise ValueError("duplicate attempt: same hypothesis/evidence/source; add genuinely new evidence or stop")
    baseline = _store(ctx, "baseline", _sources(ctx))
    return ledger.append(ctx, "iteration_begin", {**diagnostic_fields, "round": len(st["begins"]) + 1,
        "signature": signature, "source_hash": source_hash, "baseline": baseline,
        "note": note, "artifact": _evidence(ctx, note_path, "proposal"),
        "fingerprints": _fingerprints(ctx), "audit": _audit(ctx)})


def end(ctx, note_path, diff_path=None, log_path=None, outcome="no_progress"):
    st = _active(ctx)
    if not st["pending"]:
        raise ValueError("no pending round")
    if outcome not in ("improved", "no_progress", "reverted"):
        raise ValueError("outcome must be improved/no_progress/reverted")
    note = _load_note(note_path, ("action", "observation", "verification", "attribution", "limitations"))
    runs = [e for e in events(ctx) if e["kind"] == "iteration_command"
            and e["begin_n"] == st["pending"]["n"]]
    strict = st["start"].get("schema", 1) >= 2
    if st['pending'].get('diagnostic_schema') and not any(
            e['kind']=='iteration_assessment' and e.get('begin_n')==st['pending']['n'] for e in events(ctx)):
        raise ValueError('structured diagnostic round requires a reviewed assessment before end')
    if strict and not runs:
        raise ValueError("run a machine-captured command before ending the round")
    if strict and outcome == "improved" and not any(
            e["returncode"] == 0 and e.get("source_hash") == sha_obj(_sources(ctx)) for e in runs):
        raise ValueError("no successful captured check for current sources: cannot claim improved")
    if not strict:
        for path in (diff_path, log_path):
            if not path or not Path(path).is_file():
                raise ValueError(f"missing diff or verification log: {path}")
    automatic = {}
    if strict:
        old = jload(ctx.root / st["pending"]["baseline"]["path"])
        now = _sources(ctx)
        patch = []
        for name in sorted(set(old) | set(now)):
            patch.extend(difflib.unified_diff(old.get(name, "").splitlines(True),
                now.get(name, "").splitlines(True), fromfile="a/" + name, tofile="b/" + name))
        automatic = {"diff": _store(ctx, "diff", {"format": "unified", "patch": "".join(patch)}),
                     "log": _store(ctx, "verification", {"command_events": [e["n"] for e in runs]}),
                     "sources_after": _store(ctx, "sources-after", now),
                     "evidence_mode": "machine_captured"}
    before = st["pending"]["fingerprints"]
    after = _fingerprints(ctx)
    changed = {group: [name for name in sorted(set(before[group]) | set(after[group]))
                      if before[group].get(name) != after[group].get(name)]
               for group in ("spec", "scripts")}
    return ledger.append(ctx, "iteration_end", {"begin_n": st["pending"]["n"],
        "round": st["pending"]["round"], "outcome": outcome, "note": note,
        "changed_files": changed,
        "artifact": _evidence(ctx, note_path, "result"),
        **(automatic or {"diff": _evidence(ctx, diff_path, "diff"),
                         "log": _evidence(ctx, log_path, "verification"), "evidence_mode": "legacy_supplied"}),
        "fingerprints": after, "audit": _audit(ctx)})


def stop(ctx, reason, note_path, config_path=None):
    st = _active(ctx)
    if st["pending"]:
        raise ValueError("archive the pending round with end before stopping")
    if reason not in REASONS:
        raise ValueError(f"reason must be one of {REASONS}")
    note = _load_note(note_path, ("conclusion", "basis", "remaining", "next_action"))
    links=[e for e in events(ctx) if e['kind']=='iteration_validation_link' and e.get('session_n')==st['start']['n']]
    if st['start'].get('web_validation_sha256') or links:
        boundary=max([st['start']['n']]+[e['n'] for e in links])
        ends=[e for e in st['ends'] if e.get('begin_n',-1)>boundary]
        if not ends and reason!='budget_exhausted':
            raise ValueError('validation mismatch requires a completed captured diagnosis before stopping')
        if reason=='budget_exhausted' and (len(st['begins'])<st['start'].get('max_rounds',3) and
                ledger.ensemble_wall_s(ctx)/3600 < float(jload(ctx.spec('budget.json'))['estimate']['total_cpuh'])):
            raise ValueError('validation diagnosis budget is not exhausted')
    snapshot = _audit(ctx)
    # Completion means all gates checked, including report-stage gates. Do not use
    # audit.admit(target=report), which intentionally skips the target-stage gates.
    if reason in ("expected", "within_tolerance") and any(
        g["status"] not in (PASS, NA) and not (g["code"] == "F4" and g["status"] == "INCOMPLETE")
        for g in snapshot["gates"]):
        raise ValueError("unresolved gates: cannot declare expected/within_tolerance; record the actual blocker")
    if reason == "within_tolerance":
        comparisons = jload(ctx.results_dir / "anchors.json", {}) or {}
        if not any(r.get("kind") == "paper" and r.get("status") == PASS
                   for r in comparisons.get("rows", [])):
            raise ValueError("within_tolerance needs a passing paper-anchor comparison, not only green internal gates")
    event=ledger.append(ctx, "iteration_stop", {"reason": reason, "note": note,
        "artifact": _evidence(ctx, note_path, "conclusion"),
        "fingerprints": _fingerprints(ctx), "audit": snapshot})
    if __import__('fullflow').configured(ctx):
        return {**event,'terminal_followup':__import__('fullflow').maybe_restart(ctx,config_path=config_path)}
    return event


def verify(ctx):
    ok, bad = ledger.verify(ctx)
    if not ok:
        raise ValueError("ledger broken: " + "; ".join(bad))
    es = events(ctx)
    by_n = {e["n"]: e for e in es}
    for e in es:
        for key in ("artifact", "diff", "log", "baseline", "sources_after"):
            ref = e.get(key)
            if not ref:
                continue
            path = (ctx.root / ref["path"]).resolve()
            if ctx.root not in path.parents or not path.is_file() or sha_file(path) != ref["sha256"]:
                raise ValueError(f"iteration evidence missing or changed: {ref['path']}")
        if e.get("execution_receipt"):
            __import__("run_control").verify_receipt(ctx.root,e["execution_receipt"],e["execution_receipt_sha256"])
        if e["kind"] == "iteration_end" and e.get("evidence_mode") == "machine_captured":
            begin = by_n.get(e["begin_n"])
            if not begin or begin["kind"] != "iteration_begin":
                raise ValueError("iteration result has no preceding proposal")
            refs = jload(ctx.root / e["log"]["path"])["command_events"]
            if not refs or any(n not in by_n or by_n[n]["kind"] != "iteration_command" or
                    by_n[n]["begin_n"] != begin["n"] or not begin["n"] < n < e["n"] for n in refs):
                raise ValueError("verification log references missing or unrelated command events")
            old = jload(ctx.root / begin["baseline"]["path"])
            now = jload(ctx.root / e["sources_after"]["path"])
            expected = []
            for name in sorted(set(old) | set(now)):
                expected.extend(difflib.unified_diff(old.get(name, "").splitlines(True),
                    now.get(name, "").splitlines(True), fromfile="a/" + name, tofile="b/" + name))
            if jload(ctx.root / e["diff"]["path"])["patch"] != "".join(expected):
                raise ValueError("archived diff does not match before/after sources")
    import diagnostics
    diagnostics.verify(ctx, es)
    return True


def assessment(ctx, note_path):
    st = _active(ctx)
    if not st['pending']:
        raise ValueError('no pending diagnostic round')
    import diagnostics
    note = jload(note_path)
    note['input_snapshot'] = st['pending'].get('diagnostic_inputs', [])
    note = diagnostics.assess(ctx, st['pending'], [e for e in events(ctx) if e['kind']=='iteration_command'], note)
    return ledger.append(ctx,'iteration_assessment',{'begin_n':st['pending']['n'],'note':note,
                         'artifact':_evidence(ctx,note_path,'assessment'),'audit':_audit(ctx)})


def render(ctx, num):
    """Register process prose separately from measured physical numbers."""
    es = events(ctx)
    if not es:
        return ["## Correction and iteration archive", "", "No iteration session was recorded for this CASE.", ""]
    verify(ctx)
    lines = ["## Correction and iteration archive", "",
             "Agent reasoning below is process evidence, not an independent physical measurement. Gate verdicts remain authoritative.", ""]
    for e in es:
        src = f"reports/ledger.jsonl#n={e['n']}"
        def process_text(text):
            return num.raw(text, src, ledger_n=e["n"])
        lines.append(process_text(f"### {e['kind']} — ledger n={e['n']} ({e['time']})"))
        if e["kind"] == "iteration_end" and "evidence_mode" not in e:
            lines.append(process_text("- evidence_mode: legacy supplied logs; execution was not machine captured"))
        for key in ("reason", "outcome", "round", "max_rounds", "no_progress_limit", "evidence_mode", "argv", "returncode", "timed_out", "elapsed_s"):
            if key in e:
                lines.append(process_text(f"- {key}: {e[key]}"))
        for key, value in e.get("note", {}).items():
            # Avoid table syntax in arbitrary agent text confusing gate-table checks.
            value = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
            lines.append(process_text(f"- {key}: {value.replace(chr(10), ' ').replace('|', ' / ')}"))
        if "changed_files" in e:
            lines.append(process_text(f"- changed files: {json.dumps(e['changed_files'], sort_keys=True)}"))
        for key in ("artifact", "diff", "log", "baseline", "sources_after"):
            if key in e:
                ref = e[key]
                lines.append(process_text(f"- {key}: [{ref['path']}]({ref['path'].removeprefix('reports/')}) sha256={ref['sha256']}"))
        lines.append(process_text(f"- audit counts: {json.dumps(e['audit']['counts'], sort_keys=True)}"))
        lines.append("")
    st = state(ctx)
    if st and not st["stopped"]:
        lines += ["**Iteration session still open; no final reasoning conclusion has been archived.**", ""]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("--max-rounds", type=int, default=3)
    p.add_argument("--no-progress-limit", type=int, default=2)
    sub.add_parser("status")
    sub.add_parser("enter")
    p = sub.add_parser("auto", help="enter/resume RSI and archive one model proposal if blocked")
    p.add_argument("--config", default=None, help="model config; defaults to RSI/kp-transport/key")
    p.add_argument("--work-root", default=None, help="private model session directory outside the CASE")
    p = sub.add_parser("run")
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument('--diagnostic', action='store_true', default=None)
    p.add_argument('--verification', action='store_false', dest='diagnostic', default=None,
                   help='reviewed post-diagnostic repair/verification in the original CASE')
    p.add_argument("argv", nargs=argparse.REMAINDER)
    p = sub.add_parser('assess')
    p.add_argument('--note', required=True)
    p = sub.add_parser("begin")
    p.add_argument("--note", required=True)
    p = sub.add_parser("end")
    p.add_argument("--note", required=True)
    p.add_argument("--diff", default=None, help="legacy sessions only")
    p.add_argument("--log", default=None, help="legacy sessions only")
    p.add_argument("--outcome", required=True, choices=("improved", "no_progress", "reverted"))
    p = sub.add_parser("stop")
    p.add_argument('--config',default=None,help='same explicit model configuration used for this task')
    p.add_argument("--note", required=True)
    p.add_argument("--reason", required=True, choices=REASONS)
    a = ap.parse_args(argv)
    ctx = Ctx(a.root).require_spec()
    try:
        if a.cmd == "start":
            result = start(ctx, a.max_rounds, a.no_progress_limit)
        elif a.cmd == "enter":
            result = enter(ctx)
        elif a.cmd == "auto":
            result = auto(ctx, config_path=a.config, work_root=a.work_root)
        elif a.cmd == "run":
            argv = a.argv[1:] if a.argv[:1] == ["--"] else a.argv
            result = run_command(ctx, argv, a.timeout, a.diagnostic)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["returncode"] == 0 else 1
        elif a.cmd == 'assess':
            result = assessment(ctx, a.note)
        elif a.cmd == "begin":
            result = begin(ctx, a.note)
        elif a.cmd == "end":
            result = end(ctx, a.note, a.diff, a.log, a.outcome)
        elif a.cmd == "stop":
            result = stop(ctx, a.reason, a.note,config_path=a.config)
        else:
            verify(ctx)
            result = state(ctx)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if a.cmd == 'auto':
            return auto_exit_code(result)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        ap.exit(1, f"iteration: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
