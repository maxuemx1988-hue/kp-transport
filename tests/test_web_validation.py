"""Counterexamples for physical unit mapping and per-card source scoping."""
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).parents[1]/'scripts'))
import web_validation as W
import web_validation_source as V


def html(cases=None):
    cases = cases or [('first', .8, 4, 2), ('second', .9, 6, 3)]
    cards = []
    for name, ef, length, width in cases:
        size = json.dumps({'unit': 'lattice sites', 'L_x': length, 'L_y': width})
        cards.append(f'''<div class='card'><h3>{name} · DeltaG vs W</h3>
<div class='small'>W 定义: U[-W/2,W/2]（W 单位：eV）</div>
<div class='small'>notes: EF={ef} eV</div>
<table><tr><th>W</th><th>DeltaG</th><th>variance</th><th>⟨G⟩</th><th>unit</th></tr>
<tr><td>0.1</td><td>0</td><td>0</td><td>0</td><td>e2/h</td></tr>
<tr><td>0.2</td><td>0.3</td><td>0.09</td><td>1</td><td>e2/h</td></tr></table>
<div class='card'><div class='small'>system_size：{size}</div>
<div class='small'>variance_unit：e4/h2</div>
<table><tr><th>W</th><th>variance</th></tr><tr><td>0.1</td><td>0</td></tr><tr><td>0.2</td><td>0.09</td></tr></table></div></div>''')
    return ('<html><body><h2>验证case</h2>'+''.join(cards)+'<h2>Review</h2><table><tr><td>irrelevant</td></tr></table></body></html>').encode()


def test_adjacent_cards_keep_own_ef_sizes_and_duplicate_table_not_counted():
    cards = V.parse(html(), True)
    assert [c['case_id'] for c in cards] == ['first','second']
    assert [c['system_size']['L_x'] for c in cards] == [4, 6]
    assert 'EF=0.8 eV' in cards[0]['metadata'] and 'EF=0.9' not in cards[0]['metadata']
    assert all(len(c['points']) == 2 for c in cards)
    assert cards[0]['points'][0]['variance_G'] == 0
    assert cards[0]['issues'] == []


def test_plan_has_no_ordinates_and_detects_posthoc_conflict():
    raw=html()
    assert all('variance_G' not in p and 'delta_G' not in p and 'mean_G' not in p
               for c in V.parse(raw, False) for p in c['points'])
    bad=raw.replace(b'<td>0.09</td></tr>',b'<td>0.04</td></tr>',1)
    assert V.parse(bad, True)[0]['issues']


@pytest.mark.parametrize('text,expected', [('U[-W/2,W/2]',2),('uniform[-W,W]',1),
    ('U[-W/2,W]',None),('Gaussian disorder',None),('U[-v,v]',1)])
def test_interval_mapping_is_exact(text,expected):
    assert W._uniform(text)==expected


@pytest.mark.parametrize('unit,var,scale',[('e2/h',False,1.),('2e²/h',False,2.),
    ('e4/h2',True,1.),('(e²/h)²',True,1.),('foo',False,None),('e2/h',True,None)])
def test_conductance_units_are_explicit(unit,var,scale):
    assert V.measure_unit(unit,var)==scale


def test_parser_never_executes_embedded_text(tmp_path):
    marker=tmp_path/'must-not-exist'
    raw=html().replace(b'EF=0.8 eV',("EF=0.8 eV; __import__('pathlib').Path("+repr(str(marker))+").touch()").encode())
    assert V.parse(raw,False)
    assert not marker.exists()


def test_external_redirect_query_and_other_endpoint_refused():
    for url in ('https://example.com/validation/x','http://10.200.69.244:31037/view?path=paper.pdf',
                W.PREFIX+'x?source=other','http://10.200.69.244:31037@evil/validation/x'):
        with pytest.raises(ValueError):W._request(url)


def test_twelve_live_entry_domains_preserve_all_subcases_without_answers():
    fixture=json.loads((Path(__file__).parent/'fixtures/web-validation-domains.json').read_text())
    assert len(fixture['items'])==12
    assert [len(x['cases']) for x in fixture['items']]==[3,3,6,1,2,2,3,3,3,2,3,2]
    assert {c['axis'] for item in fixture['items'] for c in item['cases']}=={'W','U','K0','v'}
    for item in fixture['items']:
        ids=[c['case_id'] for c in item['cases']]
        assert len(ids)==len(set(ids))
        assert all('variance_G' not in p and 'delta_G' not in p and 'mean_G' not in p
                   for c in item['cases'] for p in c['points'])


def test_blank_or_nan_reference_is_explicit_not_dropped():
    raw=html().replace(b'<td>0.3</td>',b'<td>NaN</td>',1)
    first=V.parse(raw,True)[0]
    assert first['points'][1]['delta_G'] is None
    assert 'delta_G' in first['metrics']
