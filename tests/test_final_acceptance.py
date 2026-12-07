"""Final report acceptance checks every output gate, unlike stage entry."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import audit


@pytest.mark.parametrize('code', ['F1', 'F2', 'F3', 'F4', 'F5', 'W1', 'D1'])
@pytest.mark.parametrize('status', ['FAIL', 'INCOMPLETE', 'BLOCKED_ENV'])
def test_any_required_output_failure_blocks_final_report(code, status):
    row = {'code': code, 'stage': 'report' if code != 'D1' else 'spec',
           'status': status, 'title': code, 'detail': 'failed evidence'}
    assert not audit.admit({'gates': [row]}, 'report')[0]


def test_stage_entry_and_final_are_distinct():
    res = {'gates': [{'code': 'F1', 'stage': 'report', 'status': 'FAIL',
                      'title': 'numbers', 'detail': 'missing registry'}]}
    assert audit.admit(res, 'report', final=False)[0]
    assert not audit.admit(res, 'report')[0]


def test_optional_backend_only_allowed_for_full_pipeline_not_required_task():
    res = {'gates': [{'code': 'Q1', 'stage': 'clean', 'status': 'BLOCKED_ENV',
                      'title': 'backend', 'detail': 'dependency'}]}
    assert audit.admit(res, 'report')[0]
