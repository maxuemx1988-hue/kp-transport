"""Lattice device: model.json + geometry -> block-tridiagonal chain.

A hopping of range R along the transport axis means the Hamiltonian is invariant
under shifts of ``p = max|R_x|`` cells, not of one cell. So the chain is built out
of *blocks* of p cells; consecutive blocks couple only through V. This is the one
piece of bookkeeping that makes k^3 / k^4 terms work without special cases.

Transverse boundary: ``open`` (edges/surfaces contribute) or ``periodic`` (pure
bulk). Both the RGF solver and the mode counter use exactly these blocks, so the
clean-limit identity T = g*N_modes is a statement about the same object.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import numpy as np
import scipy.sparse as sps

from model import Model


class Geometry:
    def __init__(self, label, L, W, transverse_bc="open", dims=2, flux=0.0):
        self.label = str(label)
        self.L = int(L)
        self.W = list(W) if isinstance(W, (list, tuple)) else [int(W)]
        self.transverse_bc = transverse_bc
        self.dims = int(dims)
        self.flux = float(flux)
        if self.dims == 1:
            self.W = []

    @property
    def n_transverse(self) -> int:
        return int(np.prod(self.W)) if self.W else 1

    def transverse_sites(self):
        if not self.W:
            return [()]
        if len(self.W) == 1:
            return [(y,) for y in range(self.W[0])]
        return [(y, z) for y in range(self.W[0]) for z in range(self.W[1])]

    def shift_transverse(self, site, r):
        """Target transverse site after r, applying the boundary condition; None if removed."""
        out = []
        for coord, size, delta, bc in zip(site, self.W, r, self._tbc()):
            v = coord + delta
            if bc == "periodic":
                v %= size
            elif v < 0 or v >= size:
                return None
            out.append(v)
        return tuple(out)

    def _tbc(self):
        if isinstance(self.transverse_bc, str):
            return [self.transverse_bc] * len(self.W)
        return list(self.transverse_bc)

    def peierls(self, r, tsite):
        """Phase of a hop r from a site at transverse coordinate tsite.

        Landau gauge A = (-B*y, 0) with transport along x: the phase depends only on
        the transverse coordinate, so every block sees the same H0 and V -- which is
        why the magnetic field costs nothing in the solver. The midpoint y+R_y/2
        makes the phase exactly antisymmetric under r -> -r, so H stays Hermitian
        (build_blocks checks it).
        """
        if not self.flux:
            return 1.0
        Rx = int(r[0])
        Ry = int(r[1]) if len(r) > 1 else 0
        if Rx == 0:
            return 1.0          # A has no y-component in this gauge
        y = (tsite[0] if tsite else 0) + 0.5 * Ry
        return complex(np.exp(-2j * np.pi * self.flux * y * Rx))

    def to_json(self):
        return {"label": self.label, "L": self.L, "W": self.W,
                "transverse_bc": self.transverse_bc, "dims": self.dims,
                "flux": self.flux}


def geometry_from_spec(spec: dict) -> Geometry:
    tgt = spec["targets"]
    g = tgt["geometry"]
    import spec as S
    return Geometry(g.get("label", f"L{g['L']}W{g['W']}"), g["L"], g["W"],
                    g.get("transverse_bc", "open"), int(spec["lattice"]["dims"]),
                    flux=S.flux_per_plaquette(spec))


class Blocks:
    """H_b = H0 + disorder_b, coupling V between block b and b+1.

    `lead` is None when the leads are the central region's own material (the only
    case in which T = N_modes is an identity).  With `leads.mode: separate` it holds
    the *contact*: the lead's own blocks, its Fermi level and the interface hopping
    Vc.  Nothing else in the solver changes -- rgf.transmission asks the Blocks for
    its self-energies instead of assuming the lead is block 0.
    """

    def __init__(self, H0, V, p, dim, geo: Geometry, lead=None):
        self.H0 = H0.tocsr()
        self.V = V.tocsr()
        self.p = int(p)
        self.dim = int(dim)
        self.geo = geo
        self.lead = lead
        self.n_transverse = geo.n_transverse
        self.N = self.H0.shape[0]
        self.n_blocks = geo.L // self.p
        self.L_eff = self.n_blocks * self.p

    def self_energies(self, E, eta=0.0):
        """Retarded lead self-energies: the lead's blocks and Fermi level, not ours."""
        import leads as L

        def _d(a):
            return np.asarray(a.todense() if hasattr(a, "todense") else a, dtype=complex)

        if self.lead is None:
            return L.self_energies(_d(self.H0), _d(self.V), E)
        ld = self.lead
        return L.self_energies(_d(ld["H0"]), _d(ld["V"]), ld["EF"], Vc=_d(ld["Vc"]))

    def index(self, offset, t_index, orb):
        return (offset * self.n_transverse + t_index) * self.dim + orb

    def onsite_by_block(self, disorder=None):
        """Yield H_b for each block; disorder(x, tsite) -> scalar or dim x dim matrix."""
        if disorder is None:
            for _ in range(self.n_blocks):
                yield self.H0
            return
        for b in range(self.n_blocks):
            rows, cols, vals = [], [], []
            for o in range(self.p):
                x = b * self.p + o
                for ti, tsite in enumerate(self.geo.transverse_sites()):
                    D = np.asarray(disorder(x, tsite), dtype=complex)
                    if D.ndim == 0:
                        D = complex(D) * np.eye(self.dim)
                    nz = np.nonzero(D)
                    for a, bb in zip(*nz):
                        rows.append(self.index(o, ti, int(a)))
                        cols.append(self.index(o, ti, int(bb)))
                        vals.append(D[a, bb])
            H = self.H0 + sps.coo_matrix((vals, (rows, cols)),
                                         shape=(self.N, self.N)).tocsr()
            yield H.tocsr()

    def to_json(self):
        return {"p": self.p, "N": self.N, "n_blocks": self.n_blocks,
                "L_eff": self.L_eff, "geometry": self.geo.to_json(),
                "nnz": int(self.H0.nnz + self.V.nnz)}


def _block_matrices(model: Model, geo: Geometry, params=None):
    """(H0, V, p) for one model on one geometry."""
    dim = model.dim
    dims = model.dims
    if dims != len(geo.W) + 1:
        raise SystemExit(f"model has {dims} dims but geometry has {len(geo.W)} transverse axes")
    hops = model.onsite_and_hoppings(params)
    p = max(1, max(int(abs(r[0])) for r, _ in hops))
    nT = geo.n_transverse
    t_sites = geo.transverse_sites()
    t_index = {s: i for i, s in enumerate(t_sites)}
    ncells = 3 * p
    size = ncells * nT * dim

    rows, cols, vals = [], [], []
    for x in range(ncells):
        for ti, tsite in enumerate(t_sites):
            i0 = ((x * nT) + ti) * dim
            for r, mat in hops:
                x2 = x + int(r[0])
                if x2 < 0 or x2 >= ncells:
                    continue
                rt = tuple(int(v) for v in r[1:])
                t2 = geo.shift_transverse(tsite, rt) if rt else tsite
                if t2 is None:
                    continue
                j0 = ((x2 * nT) + t_index[t2]) * dim
                ph = geo.peierls(r, tsite)
                for a in range(dim):
                    for bb in range(dim):
                        v = mat[a, bb] * ph
                        if v != 0:
                            rows.append(i0 + a)
                            cols.append(j0 + bb)
                            vals.append(v)
    H = sps.coo_matrix((vals, (rows, cols)), shape=(size, size)).tocsr()
    blk = slice(0, p * nT * dim)
    H0 = H[blk, blk].tocsr()
    V = H[blk, slice(p * nT * dim, 2 * p * nT * dim)].tocsr()
    far = slice(2 * p * nT * dim, 3 * p * nT * dim)
    if H[blk, far].nnz or H[far, blk].nnz:
        raise SystemExit("internal: hopping range exceeds one block; p is wrong")
    herm = abs(H - H.getH()).max() if H.nnz else 0.0
    if herm > 1e-10:
        raise SystemExit(f"device Hamiltonian is not Hermitian (max {herm:.2e}); "
                         f"the model's T_R do not satisfy T_R = T_-R^dagger")
    if geo.L % p:
        raise SystemExit(f"L={geo.L} is not a multiple of the block period p={p}; "
                         f"use L in multiples of {p}")
    return H0, V, p


def build_blocks(model: Model, geo: Geometry, params=None) -> Blocks:
    H0, V, p = _block_matrices(model, geo, params)
    lead = None
    lm = getattr(model, "lead_model", None)
    if lm is not None:
        LH0, LV, lp = _block_matrices(lm, geo, params)
        if lp != p:
            raise SystemExit(
                f"the lead's block period is {lp} but the central region's is {p}: the "
                f"lead self-energy would describe a different longitudinal cell. "
                f"Give the lead the same hopping range as the centre.")
        if LH0.shape != H0.shape:
            raise SystemExit(
                f"lead block is {LH0.shape} but the central block is {H0.shape}: the lead "
                f"must have the same transverse cross-section (dim x W) as the device")
        src = getattr(model, "lead_coupling", "device")
        if src == "device":
            Vc = V
        elif src == "lead":
            Vc = LV
        elif src == "mean":
            Vc = (V + LV) * 0.5
        else:
            raise SystemExit(f"leads.coupling={src!r} not in device|lead|mean")
        lead = {"H0": LH0, "V": LV, "EF": float(model.lead_EF), "Vc": Vc,
                "Vc_source": src, "p": p, "anisotropy": _anisotropy(model, lm)}
    return Blocks(H0, V, p, model.dim, geo, lead=lead)


def _anisotropy(dev: Model, lead: Model) -> float:
    """||T_dev - T_lead|| / ||T_dev|| over all real-space terms (onsite included).

    A contact can differ in its band mass, its transverse hoppings *or* in its on-site
    level (a potential step).  All three are the same object here: the materials are
    different, so T = N_modes is not an identity.
    """
    d = {(tuple(int(x) for x in r)): m for r, m in dev.onsite_and_hoppings()}
    l = {(tuple(int(x) for x in r)): m for r, m in lead.onsite_and_hoppings()}
    num = den = 0.0
    for r in set(d) | set(l):
        a = np.asarray(d.get(r, 0.0), dtype=complex)
        b = np.asarray(l.get(r, 0.0), dtype=complex)
        den += float(np.linalg.norm(a))
        num += float(np.linalg.norm(a - b))
    return float(num / den) if den else 0.0


def make_disorder(kind: str, W: float, rng, ops=None):
    """Return disorder(x, tsite) -> matrix.

    scalar         eps * I                (non-magnetic impurities)
    magnetic       eps * (n.sigma)        (random spin direction)
    orbital-<name> eps * <name>           (sublattice/orbital-selective)
    """
    cache = {}

    def _eps(key):
        if key not in cache:
            cache[key] = rng.uniform(-0.5 * W, 0.5 * W)
        return cache[key]

    if kind == "scalar":
        def scalar(x, tsite):
            return 0.0 if W == 0 else _eps((x, tuple(tsite)))
        return scalar

    if kind == "magnetic":
        if not ops or "sx" not in ops:
            raise SystemExit("magnetic disorder needs spin operators (basis.tensor with a spin factor)")

        sx = np.asarray(ops["sx"].tolist(), dtype=complex)
        sy = np.asarray(ops["sy"].tolist(), dtype=complex)
        sz = np.asarray(ops["sz"].tolist(), dtype=complex)

        def mag(x, tsite):
            if W == 0:
                return 0.0
            k = (x, tuple(tsite))
            if k not in cache:
                v = rng.normal(size=3)
                v /= np.linalg.norm(v) + 1e-300
                cache[k] = (rng.uniform(-0.5 * W, 0.5 * W)
                            * (v[0] * sx + v[1] * sy + v[2] * sz))
            return cache[k]
        return mag

    if kind.startswith("orbital-"):
        name = kind.split("-", 1)[1]

        def orb(x, tsite):
            if W == 0:
                return 0.0
            if not ops or name not in ops:
                raise SystemExit(f"orbital disorder operator {name!r} is not in the operator basis")
            k = (x, tuple(tsite), name)
            if k not in cache:
                cache[k] = _eps((x, tuple(tsite))) * np.asarray(ops[name].tolist(), dtype=complex)
            return cache[k]
        return orb

    raise SystemExit(f"unknown disorder kind {kind!r}")


