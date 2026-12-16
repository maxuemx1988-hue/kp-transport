"""POSIX run leases, bounded process groups and immutable invocation receipts.

No shell interpretation; this supervisor is not a security sandbox.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid

from common import jdump, jload, sha_file


@contextmanager
def lease(root, name="production"):
    directory = Path(root) / "runs" / "locks"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (name + ".lock")
    with path.open("a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(f"active run holds {name} lease; inspect runs/executions before retry") from None
        try:
            yield stream.fileno()
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def group_members(pgid):
    """Linux process identity, excluding zombies which cannot write artifacts."""
    members = []
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            tail = path.read_text().rsplit(")", 1)[1].split()
            if int(tail[2]) == pgid and tail[0] != "Z":
                members.append({"pid": int(path.parent.name), "start_ticks": tail[19]})
        except (OSError, ValueError, IndexError):
            continue
    return members


def stop_group(pgid):
    if not group_members(pgid):
        return []
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return []
        until = time.monotonic() + 0.3
        while group_members(pgid) and time.monotonic() < until:
            time.sleep(0.01)
        if not group_members(pgid):
            return []
    return group_members(pgid)


def supervised(root, argv, cwd=None, env=None, timeout=3600, lease_fd=None):
    if not argv or not (0 < timeout <= 86400):
        raise ValueError("argv and a bounded positive timeout are required")
    root = Path(root).resolve()
    directory = root / "runs" / "executions" / uuid.uuid4().hex
    directory.mkdir(parents=True)
    started = time.monotonic()
    record = {"schema": 1, "run_id": directory.name, "argv": list(argv),
              "cwd": str(Path(cwd or root).resolve()), "timeout_s": timeout,
              "started_at": time.time(), "state": "starting",
              "phase": (env or {}).get("KP_MODEL_PHASE", "diagnostic")}
    if record['phase'] in ('ensemble','sizes','regime','web_validate'):
        record['worker_limit'] = 4 if (env or {}).get('JOBLIB_MULTIPROCESSING') == '1' else 1
    jdump(directory / "state.json", record)
    with (directory/"stdout.log").open("wb") as out, (directory/"stderr.log").open("wb") as err:
        proc = None
        try:
            proc = subprocess.Popen(argv, cwd=cwd or root, env=env, stdout=out, stderr=err,
                                    start_new_session=True,
                                    pass_fds=(() if lease_fd is None else (lease_fd,)))
            record.update(pid=proc.pid, pgid=proc.pid, state="child_running",
                          process_identity=group_members(proc.pid))
            jdump(directory/"state.json", record)
            try:
                code = proc.wait(timeout=timeout)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
                stop_group(proc.pid)
                code = proc.wait(timeout=2)
            remaining = stop_group(proc.pid)  # includes workers surviving their leader
            record.update(returncode=code, timed_out=timed_out,
                          remaining_processes=remaining,
                          state=("child_running" if remaining else "timed_out" if timed_out
                                 else "completed" if code == 0 else "child_failed"))
        except OSError as exc:
            record.update(returncode=127, timed_out=False, state="launch_failed",
                          error=type(exc).__name__)
        except BaseException:
            if proc is not None:
                record.update(remaining_processes=stop_group(proc.pid))
                proc.wait(timeout=2)
            record.update(state="interrupted", returncode=-1, timed_out=False)
            raise
        finally:
            record.update(ended_at=time.time(), elapsed_s=time.monotonic()-started)
            record["logs"] = {name: sha_file(directory/name) for name in ("stdout.log","stderr.log")}
            jdump(directory/"state.json", record)
            # Exclusive immutable receipt: state.json is only a live status view.
            with (directory/"receipt.json").open("x") as stream:
                json.dump(record, stream, indent=2, sort_keys=True)
    return {**record, "receipt": str((directory/"receipt.json").relative_to(root)),
            "receipt_sha256": sha_file(directory/"receipt.json"),
            "stdout": (directory/"stdout.log").read_text(errors="replace"),
            "stderr": (directory/"stderr.log").read_text(errors="replace")}


def unsealed(root):
    return [p for p in (Path(root)/'runs/executions').glob('*/state.json')
            if not p.with_name('receipt.json').exists()]


def reconcile(root):
    """Seal a crashed supervisor only after its whole recorded group has exited."""
    recovered=[]
    for path in unsealed(root):
        record=jload(path)
        if record.get('pgid') and group_members(record['pgid']):
            raise ValueError('active orphan process group for run '+record['run_id']+'; monitor or terminate it before retry')
        record.update(state='supervisor_interrupted',returncode=-1,timed_out=False,
                      ended_at=time.time(),elapsed_s=max(0.,time.time()-record['started_at']),
                      elapsed_basis='upper bound from start to recovery, not measured CPU time',
                      remaining_processes=[])
        for name in ('stdout.log','stderr.log'):
            if not (path.parent/name).exists():(path.parent/name).touch()
        record['logs']={name:sha_file(path.parent/name) for name in ('stdout.log','stderr.log')}
        jdump(path,record)
        receipt=path.with_name('receipt.json')
        with receipt.open('x') as stream:json.dump(record,stream,sort_keys=True,indent=2)
        recovered.append(dict(record,receipt=str(receipt.relative_to(root)),receipt_sha256=sha_file(receipt)))
    return recovered


def verify_receipt(root, ref, digest):
    root = Path(root).resolve()
    path = (root/ref).resolve()
    if root not in path.parents or not path.is_file() or sha_file(path) != digest:
        raise ValueError("execution receipt missing or changed")
    record = jload(path)
    for name, value in record["logs"].items():
        log = (path.parent/name).resolve()
        if path.parent != log.parent or not log.is_file() or sha_file(log) != value:
            raise ValueError("execution log missing or changed")
    return record
