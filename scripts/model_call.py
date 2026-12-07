#!/usr/bin/env python3
"""Configured model routing: main flow, bounded iteration takeover, isolated OCR.

Pipeline calls use model 1 only. Iteration calls switch to model 2 after two
unusable model-1 responses or connection failures and stay there for the session.
OCR uses its own configured primary/fallback pair and state. No model output is executed here.
"""
from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import re
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_CONFIG = Path('/public/home/maxue/RSI/kp-transport/key')
DEFAULT_MODEL = 'deepseek-v4.1-flash'
DEFAULT_FALLBACK = 'gpt-6.1-sol'
DEFAULT_OCR_MODEL = 'kimi-k3'
DEFAULT_OCR_FALLBACK = 'gemini-3.8-flash'
DEFAULT_TIMEOUT = 180.0
DEFAULT_MAX_TOKENS = 4096


class ModelError(RuntimeError):
    """Safe to display: never includes credentials or server response bodies."""


def load_config(path: Path) -> dict:
    """Read labelled lines, accepting ASCII and Chinese colons."""
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        raise ModelError('Cannot read model configuration file.') from None
    fields = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = re.split(r'[:：=]', line, maxsplit=1)
        if len(parts) == 2:
            label = re.sub(r'[\s_-]+', '', parts[0]).lower()
            fields[label] = parts[1].strip().strip('\"\'')
        elif line.startswith('sk-'):
            fields['key'] = line
    config = {
        'base_url': fields.get('baseurl', fields.get('url', '')).rstrip('/'),
        'api_key': next((fields[k] for k in ('apikey', 'key', 'token', '密钥') if fields.get(k)), ''),
        'primary': fields.get('model1', DEFAULT_MODEL),
        'fallback': fields.get('model2', DEFAULT_FALLBACK),
        'image_ocr': fields.get('imageocrmodel1', fields.get('imageocrmodel', fields.get('ocrmodel', DEFAULT_OCR_MODEL))),
        'image_ocr_fallback': fields.get('imageocrmodel2', fields.get('imageocrfallbackmodel', DEFAULT_OCR_FALLBACK)),
    }
    try:
        config['timeout'] = float(fields.get('timeout', DEFAULT_TIMEOUT))
        config['max_tokens'] = int(fields.get('maxtokens', DEFAULT_MAX_TOKENS))
    except ValueError:
        raise ModelError('Timeout and Max Tokens must be numeric.') from None
    if not math.isfinite(config['timeout']) or config['timeout'] <= 0 or config['max_tokens'] <= 0:
        raise ModelError('Timeout and Max Tokens must be positive and finite.')
    parsed = urlsplit(config['base_url'])
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.password:
        raise ModelError('Configuration requires an HTTP(S) Base URL without embedded credentials.')
    if not config['api_key']:
        raise ModelError('Missing API key: add an API Key: ... line to the configuration file.')
    if any(c in config['api_key'] for c in '\r\n'):
        raise ModelError('Invalid API key format.')
    return config


def load_state(path: Path, config: dict) -> dict:
    if not path.exists():
        return {'primary': config['primary'], 'fallback': config['fallback'],
                'active': 'primary', 'primary_failures': 0, 'attempts': []}
    try:
        state = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ModelError('Cannot read session state; preserve it and use a new session path.') from None
    if not isinstance(state, dict) or state.get('active') not in {'primary', 'fallback'}:
        raise ModelError('Invalid model session state.')
    if any(state.get(k) != config[k] for k in ('primary', 'fallback')):
        raise ModelError('Models changed; use a new session state path.')
    if (type(state.get('primary_failures')) is not int or
            not 0 <= state['primary_failures'] <= 2 or not isinstance(state.get('attempts'), list)):
        raise ModelError('Invalid model session counters.')
    if state['primary_failures'] == 2:
        state['active'] = 'fallback'
    return state


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', delete=False) as f:
            name = f.name
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.write('\n')
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward the Authorization header to a redirected endpoint.
        return None


def call_model(messages: list, config: dict, state: dict, timeout: float | None = None,
               opener=None, allow_failover: bool = True, max_tokens: int | None = None,
               disable_thinking: bool = False, response_validator=None,
               failover_on_response: bool = True,
               failover_on_not_found: bool = False) -> dict:
    """At most two primary attempts and one fallback attempt per invocation.

    DNS/connect/TLS/read errors, HTTP 408/429/5xx, truncated/empty/malformed replies
    and rejected response schemas count toward the two-attempt iteration limit.
    Auth/config errors stop immediately. A valid primary success resets failures.
    A fallback failure stops and keeps fallback selected. allow_failover=False is
    mandatory for main-flow model-1 calls. Image OCR has a separate configured fallback pair.
    Physical FAIL gates and subprocess failures are not model-call failures.
    """
    if not isinstance(messages, list) or not messages:
        raise ModelError('Messages must be a nonempty JSON array.')
    timeout = config.get('timeout', DEFAULT_TIMEOUT) if timeout is None else timeout
    max_tokens = config.get('max_tokens', DEFAULT_MAX_TOKENS) if max_tokens is None else max_tokens
    if not math.isfinite(timeout) or timeout <= 0:
        raise ModelError('Timeout must be finite and positive.')
    if type(max_tokens) is not int or max_tokens <= 0:
        raise ModelError('Max Tokens must be a positive integer.')
    opener = opener or urllib.request.build_opener(_NoRedirect()).open
    def failed_response(status, message, elapsed):
        state['attempts'].append({'model': config[state['active']], 'status': status,
                                  'elapsed_s': elapsed, 'max_tokens': max_tokens})
        if not allow_failover or not failover_on_response:
            raise ModelError(message + '; no model substitution.')
        if state['active'] == 'fallback':
            raise ModelError('Model 2 returned an unusable response; session remains on model 2.')
        state['primary_failures'] += 1
        if state['primary_failures'] >= 2:
            state['active'] = 'fallback'
    while True:
        role = state['active']
        model = config[role]
        request_data = {'model': model, 'messages': messages, 'stream': False,
                        'max_tokens': max_tokens}
        if disable_thinking and model.startswith('kimi-'):
            request_data['thinking'] = {'type': 'disabled'}
        payload = json.dumps(request_data).encode('utf-8')
        request = urllib.request.Request(
            config['base_url'] + '/chat/completions', data=payload,
            headers={'Authorization': 'Bearer ' + config['api_key'], 'Content-Type': 'application/json'},
            method='POST',
        )
        failure = None
        started = time.monotonic()
        diagnostics = {}
        try:
            with opener(request, timeout=timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            # A missing model route (404) may be handled by a configured
            # alternative; auth and malformed-request errors remain fatal.
            if (code == 404 and not failover_on_not_found) or (
                    code not in {404, 408, 429} and not 500 <= code <= 599):
                if role == 'primary':
                    state['primary_failures'] = 0
                state['attempts'].append({'model': model, 'status': 'http_error', 'http_status': code})
                raise ModelError(f'Model request rejected (HTTP {code}); check credentials/configuration.') from None
            failure = f'http_{code}'
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError, http.client.HTTPException) as exc:
            failure = 'connection_error'
            cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            # Only class names from a fixed vocabulary, never raw exception text:
            # gateways can include credentials or request bodies in error strings.
            if isinstance(cause, (TimeoutError, socket.timeout)):
                diagnostics['error_type'] = 'timeout'
            elif isinstance(cause, socket.gaierror):
                diagnostics['error_type'] = 'dns'
            elif isinstance(cause, http.client.IncompleteRead):
                diagnostics['error_type'] = 'incomplete_read'
            else:
                diagnostics['error_type'] = 'transport'
        elapsed = round(time.monotonic() - started, 3)
        if failure:
            state['attempts'].append({'model': model, 'status': failure, 'elapsed_s': elapsed,
                                      'timeout_s': timeout, **diagnostics})
            if not allow_failover:
                raise ModelError(f'Configured model connection failed ({diagnostics.get("error_type", failure)}, '
                                 f'{elapsed:g}s); no model substitution.') from None
            if role == 'fallback':
                raise ModelError(f'Model 2 connection failed ({diagnostics.get("error_type", failure)}, '
                                 f'{elapsed:g}s); session remains on model 2.') from None
            state['primary_failures'] += 1
            if state['primary_failures'] >= 2:
                state['active'] = 'fallback'
            continue
        try:
            data = json.loads(body)
            choice = data['choices'][0]
            content = choice['message']['content']
            finish = choice.get('finish_reason')
            # Never substitute reasoning_content for the final answer. In particular,
            # a reasoning model can exhaust its token budget before producing content.
            if finish == 'length':
                failed_response('truncated_response', 'Model response is incomplete (Max Tokens)', elapsed)
                continue
            if not isinstance(content, str) or not content.strip():
                raise ValueError
        except (ValueError, KeyError, IndexError, TypeError):
            failed_response('invalid_response', 'Invalid or empty final model response', elapsed)
            continue
        if response_validator is not None:
            try:
                response_validator(content)
            except (ValueError, TypeError, KeyError):
                failed_response('invalid_proposal', 'Model proposal failed schema validation', elapsed)
                continue
        if role == 'primary':
            state['primary_failures'] = 0
        # Explicit allowlist: provider responses may include secret modelKey fields.
        # Do not echo raw bodies, hidden reasoning, or arbitrary error messages.
        state['attempts'].append({'model': model, 'status': 'success', 'elapsed_s': elapsed})
        return {'model': model, 'content': content, 'usage': data.get('usage', {}),
                'fallback_active': state['active'] == 'fallback'}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    ap.add_argument('--task', choices=('pipeline', 'iteration', 'image-ocr'), default='pipeline',
                    help='image-ocr uses the independent configured OCR primary/fallback route')
    ap.add_argument('--messages', type=Path, help='JSON message array; includes task evidence and iteration protocol')
    ap.add_argument('--state', type=Path, help='persistent JSON state, unique to this iteration session')
    ap.add_argument('--timeout', type=float, default=None,
                    help='seconds per HTTP attempt (config Timeout, default 180)')
    ap.add_argument('--max-tokens', type=int, default=None,
                    help='output token cap (config Max Tokens, default 4096)')
    ap.add_argument('--check-config', action='store_true', help='validate locally; never displays credentials or calls API')
    args = ap.parse_args(argv)
    if not args.check_config and (args.messages is None or args.state is None):
        ap.error('--messages and --state are required unless --check-config is used')
    try:
        config = load_config(args.config.expanduser())
        if args.check_config:
            print(json.dumps({'configured': True, 'primary': config['primary'],
                              'fallback': config['fallback'], 'image_ocr': config['image_ocr'],
                              'image_ocr_fallback': config['image_ocr_fallback'],
                              'primary_failure_limit': 2, 'timeout_s': config['timeout'],
                              'max_tokens': config['max_tokens']}))
            return 0
        paths = [p.expanduser().resolve() for p in (args.config, args.messages, args.state)]
        if len(set(paths)) != 3:
            raise ModelError('Configuration, messages and state must be different files.')
        try:
            messages = json.loads(paths[1].read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise ModelError('Cannot read messages JSON.') from None
        if args.task == 'image-ocr':
            config = {**config, 'primary': config['image_ocr'],
                      'fallback': config['image_ocr_fallback']}
        state = load_state(paths[2], config)
        if args.task == 'pipeline' and state['active'] != 'primary':
            raise ModelError('Pipeline stages require model 1; use a distinct pipeline state.')
        try:
            result = call_model(messages, config, state, timeout=args.timeout,
                                allow_failover=args.task in ('iteration', 'image-ocr'), max_tokens=args.max_tokens,
                                disable_thinking=args.task == 'image-ocr'
                                and state['active'] == 'primary'
                                and config['primary'].startswith('kimi-'),
                                failover_on_not_found=args.task == 'image-ocr')
        finally:
            save_state(paths[2], state)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ModelError, OSError) as exc:
        message = str(exc) if isinstance(exc, ModelError) else 'Cannot read/write model session files.'
        print('model_call: ' + message, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
