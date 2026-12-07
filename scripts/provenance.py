"""Per-occurrence numeric provenance. No text-only or approximate-value acceptance."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
import yaml
import ledger
from common import jload, sha_file

TOKEN = re.compile(r'(?<![\w])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?![\w])')
MARKER = re.compile(r'<!--kp-num:(\d+)-->(.*?)<!--/kp-num-->', re.S)


def resolve(data, path):
    if not isinstance(path, list):
        raise ValueError('JSON path must be a list')
    for key in path:
        data = data[key]
    return data


def read_source(ctx, name):
    p = (ctx.root / name).resolve()
    if ctx.root not in p.parents:
        raise ValueError('source outside CASE')
    return yaml.safe_load(p.read_text()) if p.suffix in {'.yaml', '.yml'} else jload(p)


def source_event(ctx, source):
    """Only a matching sealed event binds result bytes to their producer."""
    current = sha_file(ctx.root / source)
    for event in reversed(ledger.entries(ctx)):
        if source.startswith('spec/') and event['kind'] in {'anchors', 'decision'}:
            seals = event.get('input_artifacts', {})
        elif event.get('artifact_file') == source:
            seals = {source: event.get('artifact_sha256')}
        else:
            continue
        if seals.get(source) == current:
            return event
    return None


class Num:
    def __init__(self, ctx):
        self.ctx, self.items = ctx, []

    def _render(self, item):
        item['id'] = len(self.items)
        self.items.append(item)
        return f'<!--kp-num:{item["id"]}-->{item["text"]}<!--/kp-num-->'

    def at(self, source, path, fmt=None):
        value = resolve(read_source(self.ctx, source), path)
        if fmt is None and isinstance(value, dict):
            return '{' + ', '.join(json.dumps(str(k), ensure_ascii=False) + ': ' + self.at(source, path + [k]) for k in value) + '}'
        if fmt is None and isinstance(value, list):
            return '[' + ', '.join(self.at(source, path + [i]) for i in range(len(value))) + ']'
        if isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isfinite(value):
            raise ValueError('nonfinite source number')
        event = source_event(self.ctx, source)
        if fmt is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('numeric field is not finite: ' + source + str(path))
            text = format(value, fmt)
        else:
            text = str(value) if not isinstance(value, (dict, list)) else json.dumps(value, ensure_ascii=False)
        return self._render({'kind': 'field', 'text': text, 'value': value, 'format': fmt,
            'source': source, 'json_path': path, 'source_sha256': sha_file(self.ctx.root / source),
            'ledger_n': event['n'] if event else None, 'event_sha256': event['sha'] if event else None,
            'binding': 'sealed' if event else 'UNSEALED_LEGACY_OR_UNKNOWN'})

    def __call__(self, value, fmt='.4f', source='', ledger_n=None, *, path=None):
        if path is None:
            raise ValueError('explicit JSON path required for report numbers')
        actual = resolve(read_source(self.ctx, source), path)
        if actual != value:
            raise ValueError('caller value differs from source field')
        return self.at(source, path, fmt)

    def raw(self, text, source='', ledger_n=None):
        # Process records are not measured physics and must remain in the archive
        # section. Binding is to the complete immutable event, not to an invented
        # source chosen by comparing a numeric value.
        if not source.startswith('reports/ledger.jsonl#n='):
            raise ValueError('raw report text requires an explicit ledger event')
        n = int(source.split('#n=', 1)[1])
        event = next((e for e in ledger.entries(self.ctx) if e['n'] == n), None)
        if event is None or ledger_n not in (None, n):
            raise ValueError('unknown ledger event')
        if text not in process_texts(event):
            raise ValueError('process text is not derived from cited event')
        return self._render({'kind': 'process', 'text': text, 'value': None, 'source': source,
                             'ledger_n': n, 'event_sha256': event['sha']})


def process_texts(event):
    """Independent reconstruction of permitted iteration metadata, not arbitrary raw prose."""
    allowed = {f"### {event['kind']} — ledger n={event['n']} ({event['time']})"}
    if event["kind"] == "iteration_end" and "evidence_mode" not in event:
        allowed.add("- evidence_mode: legacy supplied logs; execution was not machine captured")
    for key in ("reason", "outcome", "round", "max_rounds", "no_progress_limit", "evidence_mode", "argv", "returncode", "timed_out", "elapsed_s"):
        if key in event:
            allowed.add(f"- {key}: {event[key]}")
    for key, value in event.get("note", {}).items():
        value = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        allowed.add(f"- {key}: {value.replace(chr(10), chr(32)).replace(chr(124), chr(32) + chr(47) + chr(32))}")
    if "changed_files" in event:
        allowed.add("- changed files: " + json.dumps(event["changed_files"], sort_keys=True))
    for key in ("artifact", "diff", "log", "baseline", "sources_after"):
        if key in event:
            ref = event[key]
            allowed.add(f"- {key}: [{ref['path']}]({ref['path'].removeprefix('reports/')}) sha256={ref['sha256']}")
    if "audit" in event:
        allowed.add("- audit counts: " + json.dumps(event["audit"]["counts"], sort_keys=True))
    return allowed


def visible_text(text):
    return MARKER.sub(lambda m: m[2], text)


def verify(ctx):
    errors = []
    reg = jload(ctx.reports_dir / 'numbers.json')
    report = ctx.reports_dir / 'REPORT.md'
    if not report.exists() or not isinstance(reg, dict) or reg.get('schema') != 2:
        return ['missing strict report/registry schema 2; legacy registry is not verified']
    ok, why = ledger.verify(ctx)
    if not ok:
        return ['ledger invalid: ' + '; '.join(why)]
    events = {e['n']: e for e in ledger.entries(ctx)}
    text = report.read_text()
    items = reg.get('numbers', [])
    matches = list(MARKER.finditer(text))
    ids = [int(m[1]) for m in matches]
    if sorted(ids) != list(range(len(items))) or len(set(ids)) != len(ids):
        errors.append('numeric occurrence markers missing, duplicated or unknown')
    for m in matches:
        i = int(m[1])
        if i >= len(items):
            continue
        item = items[i]
        if item.get('id') != i or m[2] != item.get('text'):
            errors.append(f'number occurrence {i}: rendered text changed')
            continue
        try:
            event = events[item['ledger_n']]
            if event['sha'] != item['event_sha256']:
                raise ValueError('wrong ledger event hash')
            if item['kind'] == 'field':
                source = item['source']
                read_source(ctx, source)  # validates the source stays inside CASE
                if sha_file(ctx.root / source) != item['source_sha256']:
                    raise ValueError('source bytes changed')
                value = resolve(read_source(ctx, source), item['json_path'])
                if value != item['value'] or type(value) is not type(item['value']):
                    raise ValueError('source field value/type changed')
                fmt = item['format']
                expected = format(value, fmt) if fmt is not None else (json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value))
                if expected != item['text']:
                    raise ValueError('format/value differs from rendered number')
                if source.startswith('spec/'):
                    sealed = event.get('input_artifacts', {}).get(source)
                else:
                    sealed = event.get('artifact_sha256') if event.get('artifact_file') == source else None
                if sealed != item['source_sha256']:
                    raise ValueError('event does not seal this source artifact')
            elif item['kind'] == 'process':
                start = text.find('## Correction and iteration archive')
                if (start < 0 or m.start() < start or not item['source'].endswith('#n=' + str(event['n']))
                        or item['text'] not in process_texts(event)):
                    raise ValueError('process citation outside archive section')
            else:
                raise ValueError('unknown registry kind')
        except (KeyError, TypeError, ValueError, IndexError, OSError) as exc:
            errors.append(f'number occurrence {i}: {exc}')
    # Gate text is independently checked by F2. Generated headings, paths, units,
    # and code identifiers do not count as measured numbers. All other standalone
    # integers/floats require a unique occurrence marker, not matching another value.
    remainder = MARKER.sub('', text)
    remainder = re.sub(r'<!--gate-table.*?<!--/gate-table-->', '', remainder, flags=re.S)
    remainder = re.sub(r'!?\[[^]]*\]\([^)]*\)', '', remainder)
    # Only known structural code/path tokens are exempt. A measured number
    # placed in a heading or generic inline code must still have provenance.
    remainder = re.sub(r'`([^`]*)`', lambda m: '' if (
        re.fullmatch(r'(?:[A-Z]\d[bB]?|[A-Za-z_][A-Za-z0-9_]*|[^` ]*\.(?:py|json|jsonl|yaml|md|png|html))', m[1])) else m[0], remainder)
    remainder = re.sub(r'"[^"\n]*"\s*:', '', remainder)  # JSON object keys are structural labels
    remainder = remainder.replace('e^2/h', '').replace('e²/h', '')
    if TOKEN.search(remainder):
        errors.append('unregistered number outside provenance spans: ' + TOKEN.search(remainder)[0])
    if reg.get('report_sha256') != sha_file(report):
        errors.append('report bytes differ from registered report')
    return errors
