"""Export and certify H00/H01 before transport, without inverting H01.

H[n,n+1]=H01. Sparse matrix payloads and physical row coordinates are stored
inside the sealed JSON artifact, including separate lead/contact blocks.
"""
from __future__ import annotations

import _blas  # noqa: F401
import argparse
import itertools

import numpy as np
import scipy.sparse as sparse

from common import Ctx, PASS, FAIL, INCOMPLETE, NA, jload, jdump, sha_file, physics_sha
import device as D
import model as M
import spec as S


def pack(matrix):
    m = matrix.tocoo()
    return {'shape':list(m.shape), 'row':m.row.tolist(), 'col':m.col.tolist(),
            'real':m.data.real.tolist(), 'imag':m.data.imag.tolist()}


def unpack(data):
    return sparse.coo_matrix((np.asarray(data['real']) + 1j*np.asarray(data['imag']),
                              (data['row'],data['col'])), shape=data['shape']).tocsr()


def coordinates(model, blocks):
    crystal = model.data.get('crystal_geometry')
    if not crystal:
        return []
    device_to_vector = [crystal['axes'].index(ax) for ax in model.data['axes']]
    vectors = np.asarray(crystal['vectors'])
    out = []
    for offset in range(blocks.p):
        for transverse in blocks.geo.transverse_sites():
            cell = np.zeros(model.dims)
            cell[device_to_vector] = (offset,*transverse)
            for site in crystal['sites']:
                position = cell @ vectors + np.asarray(site['position'])
                for orbital in range(crystal['orbitals_per_site']):
                    out.append({'row':len(out), 'cell_device_order':[offset,*transverse],
                                'site':site['id'], 'orbital':orbital,
                                'position_paper_axes':position.tolist()})
    return out


def independent_three_layers(model, geo, p):
    """Direct bond enumeration in three physical principal layers, not block slicing."""
    coords = [(x,*t,o) for x in range(3*p) for t in geo.transverse_sites()
              for o in range(model.dim)]
    indices = {c:i for i,c in enumerate(coords)}
    rows, cols, values = [], [], []
    for c, i in indices.items():
        x, t, orbital = c[0], c[1:-1], c[-1]
        for r, h in model.onsite_and_hoppings():
            target_x = x+r[0]
            target_t = geo.shift_transverse(t,r[1:])
            if target_t is None:
                continue
            for target_orbital in range(model.dim):
                j = indices.get((target_x,*target_t,target_orbital))
                v = h[orbital,target_orbital] * geo.peierls(r,t)
                if j is not None and v != 0:
                    rows.append(i); cols.append(j); values.append(v)
    return sparse.coo_matrix((values,(rows,cols)),shape=(len(coords),len(coords))).tocsr()


def maximum(matrix):
    return float(np.max(np.abs(matrix.data), initial=0.0))


def edge_coordination(model, geo):
    crystal = model.data.get('crystal_geometry')
    expected = (crystal or {}).get('edge_coordination')
    if not crystal or expected is None:
        return {'checked':False, 'expected':expected}
    if model.dims != 2 or len(geo.W) != 1:
        return {'checked':False, 'expected':expected,
                'reason':'edge signature currently supports a 2D ribbon'}
    if geo._tbc()[0] != 'open':
        return {'checked':False, 'expected':expected,
                'reason':'open edge termination is not defined for periodic transverse boundaries'}
    device_to_vector = [crystal['axes'].index(ax) for ax in model.data['axes']]
    vectors = np.asarray(crystal['vectors'],dtype=float)
    positions = np.asarray([s['position'] for s in crystal['sites']],dtype=float)
    widths = geo.W[0]
    actual = {'low':[], 'high':[]}
    shell_distances = [float(s['distance']) for s in crystal['shell_checks']]
    inverse_vectors = np.linalg.inv(vectors)
    basis_span = max((float(np.linalg.norm(a-b)) for a in positions for b in positions), default=0.0)
    for side, ycell in (('low',0),('high',widths-1)):
        for pos in positions:
            count = 0
            for distance in shell_distances:
                paper_bounds = np.ceil((distance + basis_span + 1e-8) *
                                       np.linalg.norm(inverse_vectors, axis=0)).astype(int) + 1
                bounds = [int(paper_bounds[device_to_vector[0]]), int(paper_bounds[device_to_vector[1]])]
                for rx,ry in itertools.product(range(-bounds[0],bounds[0]+1),
                                               range(-bounds[1],bounds[1]+1)):
                    if not 0 <= ycell+ry < widths:
                        continue
                    r_local = np.zeros(2,dtype=int)
                    r_local[device_to_vector] = (rx,ry)
                    for target in positions:
                        displacement = r_local @ vectors + target - pos
                        if abs(float(np.linalg.norm(displacement))-distance) <= 1e-8:
                            count += 1
            actual[side].append(count)
    matches = all(actual.get(side)==values for side,values in expected.items())
    return {'checked':True, 'actual':actual, 'expected':expected, 'matches':matches}


def qep_certificate(blocks, energy):
    """Exercise the same surface self-energy route used by the transport solver."""
    import leads
    checks = {}
    methods = {}
    if blocks.lead is None:
        h0, v, ef, vc = blocks.H0, blocks.V, float(energy), None
        role = 'device_blocks_are_the_lead'
    else:
        lead = blocks.lead
        h0, v, ef, vc = lead['H0'], lead['V'], float(lead['EF']), lead['Vc']
        role = 'separate_lead_and_declared_interface'
    h0 = h0.toarray() if sparse.issparse(h0) else np.asarray(h0)
    v = v.toarray() if sparse.issparse(v) else np.asarray(v)
    vc = vc.toarray() if sparse.issparse(vc) else (None if vc is None else np.asarray(vc))
    for side in ('L', 'R'):
        try:
            if vc is None:
                sigma, method = leads.lead_selfenergy_with_info(h0, v, ef, side)
            else:
                sigma, method = leads.selfenergy_from_with_info(h0, v, ef, vc, side)
            if not np.isfinite(sigma).all():
                raise ValueError('surface self-energy contains non-finite values')
            checks[side] = {'status':PASS, 'self_energy_finite':True, **method}
            methods[side] = method
        except Exception as exc:
            checks[side] = {'status':FAIL, 'error':f'{type(exc).__name__}: {exc}'}
    ok = all(c['status'] == PASS for c in checks.values())
    return {'status':PASS if ok else FAIL, 'role':role, 'energy':ef, 'sides':checks,
            'methods':methods, 'note':'H01 rank is diagnostic; admission follows the actual QEP/self-energy path'}


def collect(ctx):
    sp = S.load(ctx.root)
    model = M.Model.load(ctx.root)
    if model.data.get('spec_sha256') != S.spec_sha(sp):
        raise ValueError('rebuild model: principal layers require the current spec')
    blocks = D.build_blocks(model,D.geometry_from_spec(sp),require_certificate=False)
    h, v = blocks.H0, blocks.V
    direct = independent_three_layers(model,blocks.geo,blocks.p)
    assembled = sparse.block_diag([h,h,h],format='csr')
    assembled += sparse.kron(sparse.diags([1,1],1,shape=(3,3)),v,format='csr')
    assembled += sparse.kron(sparse.diags([1,1],-1,shape=(3,3)),v.conj().T,format='csr')
    residual = maximum(direct-assembled)
    th = jload(ctx.spec('thresholds.json'),{})
    tolerance = float(th.get('model_herm',1e-9))
    rows = coordinates(model,blocks)
    ef = float((sp.get('targets') or {}).get('energies',{}).get('EF',0.0))
    qep = qep_certificate(blocks,ef)
    record = {'schema':1, 'status':PASS if residual <= tolerance else FAIL,
              'convention':'H[n,n+1]=H01; H[n+1,n]=H01 dagger',
              'solver':'RGF with QEP surface self-energies; H01 rank is recorded and actual QEP compatibility is checked',
              'model_sha':sha_file(ctx.build_dir/'model.json'),
              'spec_sha':S.spec_sha(sp), 'physics_sha':physics_sha(),
              'thresholds_sha':sha_file(ctx.spec('thresholds.json')),
              'H00':pack(h), 'H01':pack(v), 'block_period_cells':blocks.p,
              'n_blocks':blocks.n_blocks, 'row_map':rows,
              'matrix_reconstruction_residual':residual, 'tolerance':tolerance,
              'H00_hermitian_residual':maximum(h-h.conj().T),
              'geometry':blocks.geo.to_json(), 'crystal':model.data.get('crystal_geometry'),
              'H01_rank':int(np.linalg.matrix_rank(v.toarray())),
              'qep_compatibility':qep,
              'physical_geometry_certified':bool(model.data.get('crystal_geometry'))}
    if record['H00_hermitian_residual'] > tolerance or qep['status'] != PASS:
        record['status'] = FAIL
    if qep['status'] != PASS:
        record['blocker'] = 'the configured QEP surface self-energy failed at the declared lead energy'
    record['edge_termination_check'] = edge_coordination(model,blocks.geo)
    edge = record['edge_termination_check']
    if edge.get('checked') and not edge.get('matches'):
        record['status'] = FAIL
        record['blocker'] = 'open-boundary edge coordination differs from lattice.crystal.edge_coordination'
    if rows:
        positions = np.asarray([r['position_paper_axes'] for r in rows])
        device_to_vector = [record['crystal']['axes'].index(ax) for ax in model.data['axes']]
        device_vectors = np.asarray(record['crystal']['vectors'])[device_to_vector]
        record['physical'] = {'unit':(model.data.get('units') or {}).get('length'),
                              'principal_layer_translation_vector':(blocks.p*device_vectors[0]).tolist(),
                              'device_cell_edge_vectors':[(blocks.geo.L*device_vectors[0]).tolist(),
                                                          *[(w*device_vectors[i+1]).tolist() for i,w in enumerate(blocks.geo.W)]],
                              'row_position_bounds': [positions.min(axis=0).tolist(), positions.max(axis=0).tolist()],
                              'n_sites_device':blocks.L_eff*blocks.geo.n_transverse*len(record['crystal']['sites']),
                              'note':'cell box and atom-position extent differ; neither asserts paper-size equality'}
    if blocks.lead is not None:
        record['lead'] = {'H00':pack(blocks.lead['H0']), 'H01':pack(blocks.lead['V']),
                          'interface_H01':pack(blocks.lead['Vc']), 'EF':blocks.lead['EF'],
                          'H01_rank':int(np.linalg.matrix_rank(blocks.lead['V'].toarray()))}
    return record


def gate(ctx):
    sp = S.load(ctx.root)
    path = ctx.results_dir/'principal_layer.json'
    data = jload(path)
    if not data:
        return INCOMPLETE, 'run principal_layer.py after model.py, before transport', {}
    if any(data.get(k) != v for k,v in {
            'spec_sha':S.spec_sha(sp), 'physics_sha':physics_sha(),
            'model_sha':sha_file(ctx.build_dir/'model.json'),
            'thresholds_sha':sha_file(ctx.spec('thresholds.json'))}.items()):
        return FAIL, 'principal-layer certificate stale; rebuild/revalidate', {}
    current_crystal = sp.get('_crystal_geometry')
    if data.get('crystal') != current_crystal:
        return FAIL, 'principal-layer geometry/source differs from the current resolved spec', {}
    if current_crystal and current_crystal.get('source', {}).get('kind') == 'paper':
        source_sha = current_crystal['source'].get('extracted_sha256')
        if not source_sha or source_sha != sha_file(ctx.spec('extracted.json')):
            return FAIL, 'paper lattice evidence changed; rebuild/revalidate from current extracted.json', {}
    import ledger
    receipts = [e for e in ledger.entries(ctx) if e['kind']=='principal_layer']
    if not receipts or receipts[-1].get('artifact_sha256') != sha_file(path):
        return FAIL, 'principal-layer certificate missing sealed producer receipt or changed', {}
    if data['status'] != PASS:
        return FAIL, 'principal-layer reconstruction failed', {}
    if data.get('physical_geometry_certified'):
        return PASS, 'crystal geometry and H00/H01 reconstruction certified (not paper-size agreement)', {}
    return PASS, 'compiled H00/H01 reconstruction certified; atom coordinates were not declared', {}


def require(ctx):
    status, why, _ = gate(ctx)
    if status not in (PASS,NA):
        raise ValueError(why)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--root',required=True)
    args = ap.parse_args(argv)
    ctx = Ctx(args.root).require_spec()
    import pipeline, ledger
    pipeline.guard(ctx,'layers')
    data = collect(ctx)
    path = ctx.results_dir/'principal_layer.json'
    jdump(path,data)
    ledger.append(ctx,'principal_layer',{'file':'results/principal_layer.json','status':data['status']})
    print('principal_layer:',data['status'])
    return 0 if data['status']==PASS else 1


if __name__ == '__main__':
    raise SystemExit(main())
