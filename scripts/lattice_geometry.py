"""Physical sites and bond shells -> explicit route-A hoppings.

Vectors/positions are Cartesian, in meta.units.length and paper axis order.
Any linearly independent supercell is supported; the device axes select its
integer translations. A lattice name alone is never evidence for boundary
orientation or paper dimensions.
"""
from __future__ import annotations

import copy
import itertools

import numpy as np
import sympy as sp


def preset(config, dims):
    """Presets specify coordinates, not paper parameters or device sizes."""
    name = config.get('preset')
    if not name:
        return copy.deepcopy(config)
    if dims != 2:
        raise ValueError('lattice.crystal presets currently require dims=2')
    d = float(config['bond_length'])
    if not np.isfinite(d) or d <= 0:
        raise ValueError('crystal bond_length must be finite and positive')
    edge = None
    if name == 'square':
        vectors, sites, coordination = [[d, 0], [0, d]], [[0, 0]], 4
        edge = {'low': [3], 'high': [3]}
    elif name == 'honeycomb_zigzag':
        # Rectangular four-site cell; horizontal transport, open zigzag edges.
        vectors = [[np.sqrt(3)*d, 0], [0, 3*d]]
        sites = [[0, 0], [0, d], [np.sqrt(3)*d/2, 1.5*d],
                 [np.sqrt(3)*d/2, 2.5*d]]
        # Center the strip cut while retaining the same periodic honeycomb.
        sites = [[x, (y + d) % (3*d)] for x, y in sites]
        coordination = 3
        edge = {'low': [3, 3, 3, 2], 'high': [3, 3, 2, 3]}
    elif name == 'honeycomb_armchair':
        vectors = [[3*d, 0], [0, np.sqrt(3)*d]]
        sites = [[0, 0], [d, 0], [1.5*d, np.sqrt(3)*d/2],
                 [2.5*d, np.sqrt(3)*d/2]]
        coordination = 3
        edge = {'low': [2, 2, 3, 3], 'high': [3, 3, 2, 2]}
    else:
        raise ValueError('unknown crystal preset; use square, honeycomb_zigzag, '
                         'honeycomb_armchair or explicit vectors/sites/shells')
    return {**config, 'vectors': vectors,
            'edge_termination': name.removeprefix('honeycomb_') if name.startswith('honeycomb_') else name,
            'edge_coordination': edge,
            'sites': [{'id': f's{i}', 'position': p} for i, p in enumerate(sites)],
            'shells': [{'distance': d, 'expr': config['hopping'],
                        'coordination': coordination}]}


def resolve(spec):
    """Return a derived spec; never edit the user's spec or infer its basis/g."""
    raw = (spec.get('lattice') or {}).get('crystal')
    if raw is None:
        return spec
    out = copy.deepcopy(spec)
    lat = out['lattice']
    dims = int(lat['dims'])
    cfg = preset(raw, dims)
    principal_period = cfg.get('principal_period_cells', 1)
    if type(principal_period) is not int or principal_period < 1:
        raise ValueError('crystal principal_period_cells must be a positive integer')
    source = copy.deepcopy(cfg.get('source') or {})
    if source.get('kind') not in ('paper', 'textbook', 'own', 'synthetic'):
        raise ValueError('lattice.crystal.source.kind must be paper, textbook, own, or synthetic')
    for key in ('quote', 'locator'):
        if not isinstance(source.get(key), str) or not source[key].strip():
            raise ValueError('lattice.crystal.source needs a verbatim quote and locator')
    if source.get('kind') == 'paper':
        claim_id = source.get('from_claim')
        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError('paper lattice source needs from_claim in spec/extracted.json')
        from common import Ctx, jload, sha_file
        claims = (jload(Ctx(out.get('_root')).spec('extracted.json'), {}) or {}).get('items') or []
        claim = next((item for item in claims if item.get('claim') == claim_id), None)
        if claim is None:
            raise ValueError(f'lattice source from_claim={claim_id!r} is missing from spec/extracted.json')
        if claim.get('quote') != source['quote'] or claim.get('locator') != source['locator']:
            raise ValueError('paper lattice quote/locator must exactly match its extracted claim')
        source['extracted_sha256'] = sha_file(Ctx(out.get('_root')).spec('extracted.json'))
    vectors = np.asarray(cfg['vectors'], dtype=float)
    if vectors.shape != (dims, dims) or not np.isfinite(vectors).all():
        raise ValueError('crystal vectors must be a finite dims x dims Cartesian array')
    axis_names = ('x', 'y', 'z')
    vector_axes = [str(ax) for ax in cfg.get('axes', axis_names[:dims])]
    if len(vector_axes) != dims or len(set(vector_axes)) != dims or any(ax not in axis_names for ax in vector_axes):
        raise ValueError('crystal axes must name dims distinct lattice axes from x, y, z')
    vector_axis_indices = [axis_names.index(ax) for ax in vector_axes]
    targets = out.get('targets') or {}
    transport = str(targets.get('transport_axis', 'x'))
    transverse = targets.get('transverse_axes')
    transverse = list(transverse) if transverse else [ax for ax in axis_names if ax != transport][:dims-1]
    device_axes = [transport, *[str(ax) for ax in transverse]]
    if len(device_axes) != dims or set(device_axes) != set(vector_axes):
        raise ValueError('lattice.crystal.axes must match targets.transport_axis + transverse_axes')
    def embed(r):
        full = [0, 0, 0]
        for i, axis_index in enumerate(vector_axis_indices):
            full[axis_index] = int(r[i])
        return tuple(full)
    vector_lengths = np.linalg.norm(vectors, axis=1)
    if np.any(vector_lengths <= 0) or abs(float(np.linalg.det(vectors))) < 1e-12:
        raise ValueError('crystal supercell vectors must be linearly independent')
    inverse_vectors = np.linalg.inv(vectors)
    sites = cfg['sites']
    positions = np.asarray([s['position'] for s in sites], dtype=float)
    ids = [s['id'] for s in sites]
    if not sites or len(set(ids)) != len(ids) or positions.shape != (len(sites), dims):
        raise ValueError('crystal sites need distinct ids and dims-component positions')
    fractional_positions = positions @ inverse_vectors
    if not np.isfinite(positions).all() or np.any(fractional_positions < -1e-10) or np.any(fractional_positions >= 1-1e-10):
        raise ValueError('crystal Cartesian site positions must lie in the half-open supercell spanned by vectors')
    if len(np.unique(positions, axis=0)) != len(sites):
        raise ValueError('crystal sites have duplicate positions')
    norb = cfg.get('orbitals_per_site', 1)
    if type(norb) is not int or norb < 1 or len(sites)*norb != int(out['basis']['dim']):
        raise ValueError('basis.dim must equal site count * positive integer orbitals_per_site')
    basis_order = cfg.get('basis_order')
    if (not isinstance(basis_order, list) or basis_order != out['basis'].get('order')
            or len(basis_order) != len(sites)*norb or len(set(basis_order)) != len(basis_order)):
        raise ValueError('lattice.crystal.basis_order must explicitly match basis.order in site-major orbital order')
    ham = out['hamiltonian']
    # A scalar crystal tight-binding basis needs only the identity. Avoid forcing
    # users to invent a tensor-product structure for a site/orbital basis; any
    # nontrivial operators still have to be declared explicitly by the spec.
    basis = out['basis']
    if not basis.get('operators') and not basis.get('tensor'):
        basis['operators'] = [{'name':'crystal_identity',
                               'matrix':np.eye(int(basis['dim'])).tolist()}]
    if ham.get('hoppings'):
        raise ValueError('crystal and handwritten hamiltonian.hoppings are mutually exclusive')
    if float((out.get('fields', {}).get('orbital_B') or {}).get('value', 0)) != 0:
        raise ValueError('crystal orbital_B needs site-resolved Peierls phases; not implemented')
    import spec as S
    params = {name: S.psym(name) for name in S.parameters(out)}

    def matrix(expr):
        if isinstance(expr, list):
            if len(expr) != norb or any(not isinstance(row, list) or len(row) != norb for row in expr):
                raise ValueError('crystal matrix expressions must be square orbitals_per_site arrays')
            m = sp.Matrix([[sp.sympify(value, locals=params) for value in row] for row in expr])
        else:
            m = sp.sympify(expr, locals=params)
        if not isinstance(m, sp.MatrixBase):
            m = m * sp.eye(norb)
        if m.shape != (norb, norb) or not m.free_symbols <= set(params.values()):
            raise ValueError('crystal bond/onsite expr must be an orbitals_per_site matrix using declared parameters only')
        return m

    dim = len(sites)*norb
    zero = (0, 0, 0)
    onsite = S.h_symbolic(out)
    if not onsite.free_symbols <= set(params.values()):
        raise ValueError('crystal hamiltonian.terms/fields may contain onsite parameters only, not momenta')
    # h_symbolic may return an ImmutableDenseMatrix after expand; bond assembly
    # writes site-local blocks into this matrix, so make the accumulator mutable.
    table = {zero: sp.MutableDenseMatrix(onsite)}
    bonds, shell_checks = [], []
    tolerance = float(cfg.get('distance_tolerance', 1e-8))
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('crystal distance_tolerance must be finite and positive')
    shells = cfg['shells']
    if not shells:
        raise ValueError('crystal shells cannot be empty')
    distances = [float(shell['distance']) for shell in shells]
    if any(not np.isfinite(d) or d <= 0 for d in distances):
        raise ValueError('crystal shell distances must be finite and positive')
    if any(abs(a-b) <= 2*tolerance for i,a in enumerate(distances) for b in distances[i+1:]):
        raise ValueError('crystal shell distances overlap within tolerance')
    for site_i, site in enumerate(sites):
        sl = slice(site_i*norb, (site_i+1)*norb)
        table[zero][sl, sl] += matrix(site.get('onsite', '0'))
    for shell_i, shell in enumerate(shells):
        distance = distances[shell_i]
        hopping = matrix(shell['expr'])
        if hopping == sp.zeros(norb):
            raise ValueError('crystal shell hopping cannot be identically zero')
        # All candidate R that can reach a site within the target distance.
        basis_span = max((float(np.linalg.norm(a-b)) for a in positions for b in positions), default=0.0)
        bounds = np.ceil((distance + basis_span + tolerance) * np.linalg.norm(inverse_vectors, axis=0)).astype(int) + 1
        coordination = [0]*len(sites)
        for r in itertools.product(*(range(-b,b+1) for b in bounds)):
            for i, start in enumerate(positions):
                for j, end in enumerate(positions):
                    if (r,i,j) <= (tuple(-x for x in r),j,i):
                        continue  # each undirected bond once, then add its adjoint
                    displacement = np.asarray(r) @ vectors + end - start
                    length = float(np.linalg.norm(displacement))
                    if abs(length-distance) > tolerance:
                        continue
                    r_full = embed(r)
                    backward = embed(tuple(-x for x in r))
                    table.setdefault(r_full, sp.zeros(dim))
                    table.setdefault(backward, sp.zeros(dim))
                    si, sj = slice(i*norb,(i+1)*norb), slice(j*norb,(j+1)*norb)
                    table[r_full][si,sj] += hopping
                    table[backward][sj,si] += hopping.conjugate().T
                    coordination[i] += 1
                    coordination[j] += 1
                    bonds.append({'shell':shell_i, 'from':ids[i], 'to':ids[j],
                                  'R':list(r_full), 'length':length})
        expected = shell.get('coordination')
        if expected is not None and (type(expected) is not int or any(c != expected for c in coordination)):
            raise ValueError(f'crystal shell {shell_i} coordination {coordination} != {expected}')
        if not any(coordination):
            raise ValueError(f'crystal shell {shell_i} generates no bonds')
        shell_checks.append({'distance':distance, 'coordination':coordination})
    if sp.simplify(table[zero] - table[zero].conjugate().T) != sp.zeros(dim):
        raise ValueError('crystal onsite is not Hermitian')
    lat['a'] = [1.0, 1.0, 1.0]
    for i, axis_index in enumerate(vector_axis_indices):
        lat['a'][axis_index] = float(vector_lengths[i])
    lat['mapping'] = {'rule':'explicit-crystal',
                      'declared_powers':{ax:0 for ax in axis_names}}
    ham['hoppings'] = [{'R':list(r),'expr':str(m)} for r,m in sorted(table.items())]
    # Store immutable geometry in compiled model; matrix row order is site-major.
    out['_crystal_geometry'] = {'vectors':vectors.tolist(), 'axes':vector_axes, 'sites':sites,
                                'orbitals_per_site':norb, 'basis_order':basis_order,
                                'principal_period_cells':principal_period,
                                'shell_checks':shell_checks,
                                'bonds':bonds, 'source':source,
                                'preset':cfg.get('preset'),
                                'edge_termination':cfg.get('edge_termination'),
                                'edge_coordination':cfg.get('edge_coordination'),
                                'boundary_note':'open cuts at supercell boundaries; coordinates determine termination'}
    return out
