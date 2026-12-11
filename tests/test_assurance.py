"""Diagnostic interpretation and reference metadata cannot impersonate scientific acceptance."""
import json
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import iterate, diagnostics, reference_evidence as R, checks, ledger
from common import jdump, jload, sha_file
from init import scaffold


def primary(x): return x

def independent(x): return x+0


@pytest.fixture
def ctx(tmp_path,monkeypatch):
    ctx=scaffold(tmp_path/'case')
    task=jload(ctx.spec('task.json'));task['status']='ready'
    jdump(ctx.spec('task.json'),task)
    monkeypatch.setattr(iterate,'_audit',lambda _:{'stage':'report','counts':{},'gates':[]})
    return ctx


def plan(ctx):
    note={'problem':'clean transmission loss','hypothesis':'finite absorption',
          'expected_effect':'loss scales with eta','discriminator':'compare eta limits',
          'scope':'diagnostic only','rollback':'no production changes',
          'evidence':['spec/model.yaml'], 'diagnostic':{'schema':1,
          'symptom':'clean transmission below integer','affected_gate':'K1',
          'experiment':'vary absorption at fixed Hamiltonian','limitations':'small diagnostic geometry',
          'hypotheses':[{'id':'eta','cause':'absorption','predicted_observation':'loss vanishes at eta zero'},
                        {'id':'contact','cause':'interface mismatch','predicted_observation':'loss persists at eta zero'}]}}
    path=ctx.root/'plan.json';jdump(path,note);return path


def test_new_round_requires_falsifiable_plan(ctx):
    iterate.start(ctx)
    p=plan(ctx);data=jload(p);del data['diagnostic'];jdump(p,data)
    with pytest.raises(ValueError,match='schema'):
        iterate.begin(ctx,p)


def test_experiment_is_isolated_and_assessed_without_production_pass(ctx):
    iterate.start(ctx);begin=iterate.begin(ctx,plan(ctx))
    original=ctx.results_dir/'stats.json';jdump(original,{'sentinel':True});before=sha_file(original)
    command=iterate.run_command(ctx,[sys.executable,'-c',
        "from pathlib import Path; Path('results/stats.json').write_text('{}'); print('observed eta effect')"])
    assert sha_file(original)==before
    assert command['diagnostic_only'] and not command['production_mutations']
    assert (ctx.root/command['execution_root']/'results'/'stats.json').exists()
    assert not ledger.of(ctx,'stats')
    p=ctx.root/'assessment.json'
    jdump(p,{'schema':1,'verdict':'supports','hypothesis_id':'eta','command_events':[command['n']],
             'observation':'zero absorption removes loss','basis':'captured discriminator output',
             'limitations':'host interpretation','next_action':'review minimal solver fix'})
    assessment=iterate.assessment(ctx,p)
    assert assessment['note']['scientific_admission'] is False
    result=ctx.root/'result.json';jdump(result,dict(action='diagnosis only',observation='loss explained',
        verification='captured output',attribution='supports eta',limitations='no production change'))
    iterate.end(ctx,result,outcome='no_progress')
    assert iterate.verify(ctx)
    ctx.spec('model.yaml').write_text(ctx.spec('model.yaml').read_text()+'\n# later reviewed repair\n')
    assert iterate.verify(ctx)  # historical evidence binds its immutable snapshot
    assert not ledger.of(ctx,'stats')
    stored=ctx.root/assessment['artifact']['path'];stored.write_text('{}')
    assert checks.f4(ctx)[0]=='FAIL'


def test_diagnostic_detects_attempted_mutation_of_original_case(ctx):
    iterate.start(ctx);begin=iterate.begin(ctx,plan(ctx))
    target=ctx.results_dir/'stats.json';jdump(target,{'production':'keep'});before=target.read_bytes()
    command=iterate.run_command(ctx,[sys.executable,'-c',
        "import pathlib; pathlib.Path("+repr(str(target))+').write_text(\"tampered\")'])
    assert command['production_mutations']['results/stats.json']['before'] != command['production_mutations']['results/stats.json']['after']
    target.write_bytes(before) # test fixture cleanup; production code deliberately does not roll back user files
    p=ctx.root/'assessment.json'
    jdump(p,{'schema':1,'verdict':'supports','hypothesis_id':'eta','command_events':[command['n']],
             'observation':'claimed positive','basis':'captured output','limitations':'test',
             'next_action':'none'})
    with pytest.raises(ValueError,match='mutated production'):
        diagnostics.assess(ctx,iterate.state(ctx)['pending'],[command],jload(p))


def test_failed_experiment_cannot_support_hypothesis(ctx):
    iterate.start(ctx);begin=iterate.begin(ctx,plan(ctx))
    command=iterate.run_command(ctx,[sys.executable,'-c','raise SystemExit(2)'])
    note={'schema':1,'verdict':'supports','hypothesis_id':'eta','command_events':[command['n']],
          'observation':'failed','basis':'exit 2','limitations':'no result','next_action':'new test'}
    with pytest.raises(ValueError,match='inconclusive'):
        diagnostics.assess(ctx,begin,[command],note)
    note['verdict']='inconclusive'
    assert diagnostics.assess(ctx,begin,[command],note)['verdict']=='inconclusive'


def test_diagnostic_cannot_seal_production(ctx,monkeypatch):
    monkeypatch.setenv('KP_DIAGNOSTIC_ONLY','1')
    with pytest.raises(ValueError,match='diagnostic-only'):
        ledger.append(ctx,'stats',{'file':'results/stats.json'})


def test_new_task_assurance_policy_is_versioned_and_explicit(tmp_path):
    from init import scaffold
    import task_contract as T
    ctx=scaffold(tmp_path)
    task={'schema':1,'status':'ready','mode':'solver_validation','request':'r','objective':'o',
          'scope_basis':'s','coverage':[],'deliverables':[],'excluded':[],
          'assurance':{'schema':1,'diagnostics':True,'references':True}}
    assert not any('assurance' in x for x in T.validate(ctx,task))
    task['assurance']={'schema':2,'diagnostics':True,'references':True}
    assert any('assurance needs schema=1' in x for x in T.validate(ctx,task))
    task['assurance']={'schema':1,'diagnostics':'yes','references':True}
    assert any('explicit boolean' in x for x in T.validate(ctx,task))


def reference(tmp_path):
    a=tmp_path/'solver_a.py';b=tmp_path/'solver_b.py'
    a.write_text('def transmission(): return 1\n');b.write_text('def scatter(): return 1\n')
    return {'schema':1,'class':'independent_solver','scope':'clean device',
            'assumptions':['same eta'],'limitations':['small system'],'shared_components':['Hamiltonian'],
            'primary':{'entrypoint':'a.transmission','source':str(a),'sha256':sha_file(a)},
            'reference':{'entrypoint':'b.scatter','source':str(b),'sha256':sha_file(b)},
            'validation':{'status':'PASS','method':'unitarity','residual':0.,'limit':1e-8}}


def test_independence_and_reference_validity(tmp_path):
    r=reference(tmp_path);assert R.validate(r,True)==[]
    r['reference']=dict(r['primary'])
    assert any('not independent' in x for x in R.validate(r,True))


@pytest.mark.parametrize('kind',['internal_identity','qualitative_figure','paper_numerical'])
def test_qualitative_or_internal_reference_cannot_satisfy_backend(tmp_path,kind):
    r=reference(tmp_path);r['class']=kind
    assert any('independent executable' in x for x in R.validate(r,True))


def test_q1_checks_own_reference_before_numeric_residual(ctx):
    r=reference(ctx.root);jdump(ctx.results_dir/'backend.json',
        {'status':'PASS','rel_diff':0.,'reference_provenance':r})
    assert checks.q1(ctx)[0]=='PASS'
    Path(r['reference']['source']).write_text('changed')
    assert checks.q1(ctx)[0]=='FAIL'
