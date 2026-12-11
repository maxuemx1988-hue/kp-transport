"""Versioned trust metadata for numerical references; it never replaces gate or physics review."""
from pathlib import Path
import inspect, math
from common import PASS, FAIL, INCOMPLETE, NA, sha_file, SKILL_DIR

CLASSES={'analytic_limit','independent_solver','independent_discretization',
         'internal_identity','paper_numerical','qualitative_figure'}
INDEPENDENT={'independent_solver','independent_discretization'}
EXECUTABLE={'analytic_limit','independent_solver','independent_discretization','internal_identity'}


def implementation(function):
    path=Path(inspect.getsourcefile(function)).resolve()
    try: source=str(path.relative_to(SKILL_DIR))
    except ValueError: source=str(path)
    return {'entrypoint':function.__module__+'.'+function.__qualname__,
            'source':source,'sha256':sha_file(path)}


def _source_path(source):
    p=Path(source)
    return p.resolve() if p.is_absolute() else (SKILL_DIR/p).resolve()


def validate(record, require_independent=False):
    errors=[]
    if not isinstance(record,dict) or record.get('schema')!=1:
        return ['reference provenance missing or legacy; rerun validation under the registered assurance schema']
    kind=record.get('class')
    if kind not in CLASSES:errors.append('unsupported reference class')
    for field in ('scope','assumptions','limitations','shared_components'):
        if not record.get(field):errors.append('reference requires '+field)
    validation=record.get('validation') or {}
    if validation.get('status')!=PASS or not validation.get('method'):
        errors.append('reference has no successful self-validation')
    residual=validation.get('residual');limit=validation.get('limit')
    if not isinstance(residual,(int,float)) or not isinstance(limit,(int,float)) or not math.isfinite(residual) or not math.isfinite(limit) or residual<0 or limit<=0 or residual>limit:
        errors.append('reference self-validation residual is missing or exceeds its declared limit')
    if require_independent and kind not in INDEPENDENT:
        errors.append('this gate requires independent executable solver evidence, not qualitative/internal evidence')
    if kind in INDEPENDENT:
        implementations=[]
        for key in ('primary','reference'):
            value=record.get(key) or {};implementations.append(value)
            path=_source_path(value.get('source',''))
            if not value.get('entrypoint') or not path.is_file() or sha_file(path)!=value.get('sha256'):
                errors.append(key+' implementation missing or changed')
        a,b=implementations
        if a.get('entrypoint')==b.get('entrypoint') or a.get('sha256')==b.get('sha256'):
            errors.append('reference and tested implementation are not independent')
    elif kind=='analytic_limit':
        oracle=record.get('oracle') or {}
        if not oracle.get('derivation') or not oracle.get('locator'):
            errors.append('analytic_limit needs a derivation and source locator')
    elif kind=='internal_identity':
        if not record.get('identity'):
            errors.append('internal_identity needs an explicit algebraic identity')
    elif kind in ('paper_numerical','qualitative_figure'):
        source=record.get('source') or {};artifacts=source.get('artifacts') or []
        if not source.get('locator') or not artifacts:
            errors.append(kind+' needs source locator and hashed source artifacts')
        for item in artifacts:
            path=Path(item.get('path','')).resolve()
            if not path.is_file() or sha_file(path)!=item.get('sha256'):
                errors.append(kind+' source artifact missing or hash mismatch')
        if kind=='qualitative_figure' and record.get('numeric_pass'):
            errors.append('qualitative figure evidence cannot establish quantitative PASS')
    return errors


def gate(ctx, backend):
    import assurance
    if not assurance.enabled(ctx,'references'):
        return [] # old CASEs are never retrospectively restamped
    provenance=backend.get('reference_provenance')
    return validate(provenance,require_independent=True)


def kwant_reference(primary, reference, residual, limit):
    return {'schema':1,'class':'independent_solver',
            'scope':'clean two-terminal transmission at the same real energy and registered geometry',
            'assumptions':['elastic coherent transport','identical Hamiltonian, contacts and eta=0'],
            'limitations':['shared compiled Hamiltonian; does not independently verify paper transcription or disorder'],
            'shared_components':['model compiler','material parameters','geometry and hopping definitions'],
            'primary':implementation(primary),'reference':implementation(reference),
            'validation':{'status':PASS if residual<=limit else FAIL,
                          'method':'unitarity residual of the independently calculated scattering matrix',
                          'residual':float(residual),'limit':float(limit)}}
