"""Exercise routing and credential boundaries without contacting a provider."""
import importlib.util
import http.client
import io
import json
from pathlib import Path
import urllib.error

import pytest

SPEC = importlib.util.spec_from_file_location('kp_model_call', Path(__file__).parents[1] / 'scripts/model_call.py')
client = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(client)


def config():
    return {'base_url': 'https://example.invalid/v1', 'api_key': 'test-secret',
            'primary': 'deepseek-v4.1-flash', 'fallback': 'gpt-6.1-sol',
            'image_ocr': 'kimi-k3', 'image_ocr_fallback': 'gemini-3.8-flash'}


def response(content='propose a discriminator'):
    return io.BytesIO(json.dumps({'choices': [{'message': {'content': content}}]}).encode())


def state(tmp_path):
    return client.load_state(tmp_path / 'state.json', config())


def test_primary_success_never_calls_fallback(tmp_path):
    seen = []
    def opener(req, timeout):
        seen.append(json.loads(req.data)['model'])
        assert req.full_url == 'https://example.invalid/v1/chat/completions'
        assert req.get_header('Authorization') == 'Bearer test-secret'
        assert timeout == 12
        assert json.loads(req.data)['max_tokens'] == 4096
        return response()
    s = state(tmp_path)
    result = client.call_model([{'role': 'user', 'content': 'audit'}], config(), s, 12, opener)
    assert seen == ['deepseek-v4.1-flash']
    assert result['fallback_active'] is False
    assert s['primary_failures'] == 0


@pytest.mark.parametrize('error', [urllib.error.URLError('DNS'), TimeoutError('timeout'),
                                    http.client.IncompleteRead(b'partial'),
                                    urllib.error.HTTPError('url', 429, 'rate limited', {}, None),
                                    urllib.error.HTTPError('url', 503, 'unavailable', {}, None)])
def test_two_failures_switch_and_persist_for_next_call(tmp_path, error):
    seen = []
    def opener(req, timeout):
        seen.append(json.loads(req.data)['model'])
        if len(seen) <= 2:
            raise error
        return response()
    s = state(tmp_path)
    result = client.call_model([{'role': 'user', 'content': 'audit'}], config(), s, opener=opener)
    assert seen == ['deepseek-v4.1-flash', 'deepseek-v4.1-flash', 'gpt-6.1-sol']
    assert result['fallback_active']
    path = tmp_path / 'state.json'
    client.save_state(path, s)
    serialized = path.read_text()
    assert 'test-secret' not in serialized
    restored = client.load_state(path, config())
    client.call_model([{'role': 'user', 'content': 'next'}], config(), restored, opener=opener)
    assert seen[-1] == 'gpt-6.1-sol'
    assert len(seen) == 4


def test_recovery_after_one_failure_resets_streak(tmp_path):
    seen = []
    def opener(req, timeout):
        seen.append(json.loads(req.data)['model'])
        if len(seen) == 1:
            raise urllib.error.URLError('connection reset')
        return response()
    s = state(tmp_path)
    client.call_model([{'role': 'user', 'content': 'audit'}], config(), s, opener=opener)
    assert seen == ['deepseek-v4.1-flash'] * 2
    assert s['primary_failures'] == 0
    assert s['active'] == 'primary'


@pytest.mark.parametrize('code', [400, 401, 403])
def test_auth_and_configuration_errors_do_not_failover(tmp_path, code):
    seen = []
    def opener(req, timeout):
        seen.append(req)
        raise urllib.error.HTTPError('url', code, 'test-secret', {}, io.BytesIO(b'test-secret'))
    s = state(tmp_path)
    with pytest.raises(client.ModelError) as err:
        client.call_model([{}], config(), s, opener=opener)
    assert len(seen) == 1
    assert s['primary_failures'] == 0
    assert 'test-secret' not in str(err.value)
    assert 'test-secret' not in json.dumps(s)


def test_fallback_failure_is_bounded_and_stays_selected(tmp_path):
    seen = []
    def opener(req, timeout):
        seen.append(json.loads(req.data)['model'])
        raise TimeoutError('test-secret')
    s = state(tmp_path)
    with pytest.raises(client.ModelError, match='Model 2 connection failed'):
        client.call_model([{}], config(), s, opener=opener)
    assert len(seen) == 3
    assert s['active'] == 'fallback'
    assert 'test-secret' not in json.dumps(s)


@pytest.mark.parametrize('body', [b'not JSON', b'{}', b'{"choices": []}',
                                  b'{"choices": [{"message": {"content": ""}}]}'])
def test_invalid_response_is_bounded_and_switches_iteration_model(tmp_path, body):
    s = state(tmp_path)
    with pytest.raises(client.ModelError, match='Model 2 returned an unusable'):
        client.call_model([{}], config(), s, opener=lambda *a, **k: io.BytesIO(body))
    assert s['active'] == 'fallback'
    assert s['primary_failures'] == 2
    assert len(s['attempts']) == 3


def test_config_supports_local_labels_and_detects_missing_key(tmp_path):
    path = tmp_path / 'key'
    text = 'Base URL： https://example.invalid/v1\nmodel 1：deepseek-v4.1-flash\nmodel 2：gpt-6.1-sol\n'
    path.write_text(text)
    with pytest.raises(client.ModelError, match='Missing API key'):
        client.load_config(path)
    path.write_text(text + 'API Key: test-secret\n')
    assert client.load_config(path) == {**config(), 'image_ocr': 'kimi-k3',
                                         'timeout': 180.0, 'max_tokens': 4096}


def test_cli_preserves_failover_state_even_when_fallback_fails(tmp_path, monkeypatch, capsys):
    key = tmp_path / 'key'
    key.write_text('Base URL: https://example.invalid/v1\nAPI Key: test-secret\n')
    messages = tmp_path / 'messages.json'
    messages.write_text('[{"role": "user", "content": "audit"}]')
    path = tmp_path / 'state.json'
    class Opener:
        def open(self, *args, **kwargs):
            raise urllib.error.URLError('test-secret')
    monkeypatch.setattr(client.urllib.request, 'build_opener', lambda *args: Opener())
    assert client.main(['--config', str(key), '--task', 'iteration', '--messages', str(messages), '--state', str(path)]) == 2
    assert json.loads(path.read_text())['active'] == 'fallback'
    output = capsys.readouterr()
    assert 'test-secret' not in output.out + output.err


def test_ocr_config_reads_primary_and_fallback_labels(tmp_path):
    path = tmp_path / 'key'
    path.write_text('Base URL: https://example.invalid/v1\nAPI Key: test-secret\n'
                    'image ocr model 1：kimi-k3\nimage ocr model 2：gemini-3.8-flash\n')
    loaded = client.load_config(path)
    assert loaded['image_ocr'] == 'kimi-k3'
    assert loaded['image_ocr_fallback'] == 'gemini-3.8-flash'


def test_legacy_single_ocr_label_uses_compatible_defaults(tmp_path):
    path = tmp_path / 'key'
    path.write_text('Base URL: https://example.invalid/v1\nAPI Key: test-secret\n'
                    'image ocr model: kimi-k3\n')
    loaded = client.load_config(path)
    assert loaded['image_ocr'] == 'kimi-k3'
    assert loaded['image_ocr_fallback'] == 'gemini-3.8-flash'


def test_ocr_cli_sends_image_to_kimi_without_altering_iteration_state(tmp_path, monkeypatch, capsys):
    key = tmp_path / 'key'
    key.write_text('Base URL: https://example.invalid/v1\nAPI Key: test-secret\n'
                   'image ocr model 1: kimi-k3\nimage ocr model 2: gemini-3.8-flash\n')
    messages = tmp_path / 'messages.json'
    image_part = {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,abc'}}
    messages.write_text(json.dumps([{'role': 'user', 'content': [
        {'type': 'text', 'text': 'Transcribe this page'}, image_part]}]))
    iteration_path = tmp_path / 'iteration.json'
    client.save_state(iteration_path, state(tmp_path))
    before = iteration_path.read_bytes()
    seen = []
    class Opener:
        def open(self, req, timeout):
            seen.append(json.loads(req.data))
            return response('recognized page')
    monkeypatch.setattr(client.urllib.request, 'build_opener', lambda *args: Opener())
    path = tmp_path / 'ocr.json'
    assert client.main(['--config', str(key), '--task', 'image-ocr', '--messages', str(messages),
                        '--state', str(path)]) == 0
    assert seen[0]['model'] == 'kimi-k3'
    assert seen[0]['thinking'] == {'type': 'disabled'}
    assert seen[0]['max_tokens'] == 4096
    assert seen[0]['messages'][0]['content'][1] == image_part
    assert json.loads(capsys.readouterr().out)['model'] == 'kimi-k3'
    assert iteration_path.read_bytes() == before


@pytest.mark.parametrize('failure', ['timeout', 'invalid_response', 'truncated', 'model_not_found'])
def test_ocr_failover_uses_configured_ocr_model_two(tmp_path, failure):
    s = state(tmp_path)
    ocr_config = {**config(), 'primary': 'kimi-k3', 'fallback': 'gemini-3.8-flash'}
    s.update(primary='kimi-k3', fallback='gemini-3.8-flash')
    seen = []
    def opener(req, timeout):
        payload = json.loads(req.data)
        seen.append((payload['model'], payload.get('thinking')))
        if len(seen) <= 2:
            if failure == 'timeout':
                raise TimeoutError()
            if failure == 'invalid_response':
                return io.BytesIO(b'{"choices": []}')
            if failure == 'model_not_found':
                raise urllib.error.HTTPError('url', 404, 'model unavailable', {}, None)
            return io.BytesIO(json.dumps({'choices':[{'finish_reason':'length',
                'message':{'content':'partial'}}]}).encode())
        return response('recognized page')
    result = client.call_model([{}], ocr_config, s, opener=opener,
                               allow_failover=True, disable_thinking=True,
                               failover_on_not_found=True)
    assert [model for model, _ in seen] == ['kimi-k3', 'kimi-k3', 'gemini-3.8-flash']
    assert seen[0][1] == {'type': 'disabled'}
    assert seen[2][1] is None
    assert result['model'] == 'gemini-3.8-flash'
    assert s['active'] == 'fallback'


def test_config_timeout_token_limit_and_request_overrides(tmp_path):
    p = tmp_path / 'key'
    p.write_text('Base URL: https://example.invalid/v1\nAPI Key: test-secret\nTimeout: 240\nMax Tokens: 8192\n')
    cfg = client.load_config(p)
    seen = []
    def opener(req, timeout):
        seen.append((json.loads(req.data), timeout))
        return response()
    client.call_model([{}], cfg, state(tmp_path), opener=opener)
    assert seen[0][0]['max_tokens'] == 8192
    assert seen[0][1] == 240
    client.call_model([{}], cfg, state(tmp_path), timeout=15, max_tokens=256, opener=opener)
    assert seen[1][0]['max_tokens'] == 256
    assert seen[1][1] == 15


def test_timeout_has_safe_specific_diagnostics(tmp_path):
    s = state(tmp_path)
    def opener(*args, **kwargs):
        raise urllib.error.URLError(TimeoutError('test-secret'))
    with pytest.raises(client.ModelError):
        client.call_model([{}], config(), s, timeout=30, opener=opener)
    assert len(s['attempts']) == 3
    assert all(a['error_type'] == 'timeout' and a['timeout_s'] == 30 for a in s['attempts'])
    assert 'test-secret' not in json.dumps(s)


@pytest.mark.parametrize('content', ['', 'partial final'])
def test_token_exhaustion_triggers_bounded_iteration_failover(tmp_path, content):
    s = state(tmp_path)
    body = json.dumps({'choices': [{'finish_reason': 'length', 'message': {
        'content': content, 'reasoning_content': 'private reasoning'}}]}).encode()
    with pytest.raises(client.ModelError, match='Model 2 returned an unusable'):
        client.call_model([{}], config(), s, opener=lambda *a, **k: io.BytesIO(body))
    assert s['attempts'][0]['status'] == 'truncated_response'
    assert s['active'] == 'fallback'
    assert len(s['attempts']) == 3
    assert 'private reasoning' not in json.dumps(s)


def test_response_does_not_echo_gateway_keys_or_reasoning(tmp_path):
    body = json.dumps({'modelKey': 'provider-secret', 'choices': [{'finish_reason': 'stop',
        'message': {'content': 'answer', 'reasoning_content': 'private reasoning'}}]}).encode()
    result = client.call_model([{}], config(), state(tmp_path), opener=lambda *a, **k: io.BytesIO(body))
    assert result['content'] == 'answer'
    assert 'provider-secret' not in json.dumps(result)
    assert 'private reasoning' not in json.dumps(result)


def test_no_redirect_forwards_credentials():
    redirect = client._NoRedirect()
    assert redirect.redirect_request(None, None, 302, '', {}, 'https://elsewhere.invalid') is None
