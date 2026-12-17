"""Recursive Green's function (RGF) solver and exact mode counter.

No Kwant needed: the solver works on the (H0, V) blocks produced by device.py, so
it is available in any environment and it is the reference against which the Kwant
backend is compared. Leads are solved exactly (leads.py), so `eta` is only a
numerical guard on the device Green's function and defaults to 0.

Conventions (H[i,i+1] = V):
    Sigma_L = V^dag g V          (left lead, surface GF g)
    Sigma_R = V g V^dag          (right lead)
    G_1B    = g_1 V g_2 ... g_B
    T       = Tr[Gamma_L G_1B Gamma_R G_1B^dag]
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import numpy as np
import scipy.linalg as sla


def _dense(a):
    return np.asarray(a.todense() if hasattr(a, "todense") else a, dtype=complex)


def self_energies(H0, V, E, eta=0.0):
    """Retarded lead self-energies from the exact QEP (see leads.py)."""
    import leads
    return leads.self_energies(_dense(H0), _dense(V), E)


def _lead_sigma(blocks, E):
    """Self-energies of *this device's* contacts (Blocks knows, not the solver)."""
    if getattr(blocks, "self_energies", None) is not None:
        return blocks.self_energies(E)
    return self_energies(blocks.H0, blocks.V, E)


def green_1B(blocks, E, SL, SR, eta=1e-8, disorder=None):
    """Block-to-block Green's function G_1B for *arbitrary* lead self-energies.

    Transmission needs only Tr[Gamma_L G_1B Gamma_R G_1B^dag], so the leads can be
    different objects from the device (andreev.py: normal leads on a BdG centre).
    Also returns G_11, which is what the reflection matrix needs.
    """
    H0d = np.asarray(blocks.H0.todense(), dtype=complex)
    V = np.asarray(blocks.V.todense(), dtype=complex)
    N = blocks.N
    z = E + 1j * eta
    Hlist = list(blocks.onsite_by_block(disorder))
    B = len(Hlist)
    gs = []
    G1B = None
    for i, Hb in enumerate(Hlist):
        A = z * np.eye(N) - np.asarray(Hb.todense(), dtype=complex)
        if i == 0:
            A = A - SL
        else:
            A = A - V.conj().T @ gs[-1] @ V
        if i == B - 1:
            A = A - SR
        g = sla.inv(A)
        gs.append(g)
        G1B = g.copy() if i == 0 else G1B @ V @ g
    # The forward sweep gives g[n] = the *left-connected* block GF; G[n] (what the
    # reflection matrix needs) additionally contains the return paths:
    #   G[n] = g[n] + g[n] V G[n+1] V^dag g[n]
    Gn = gs[-1].copy()
    for n in range(B - 2, -1, -1):
        Gn = gs[n] + gs[n] @ V @ Gn @ V.conj().T @ gs[n]
    G11 = Gn
    return G1B, G11, V


def sparse_contacts(blocks, E):
    SL, SR = _lead_sigma(blocks, E)
    GL, GR = 1j * (SL - SL.conj().T), 1j * (SR - SR.conj().T)
    values, vectors = sla.eigh(GR)
    keep = values > max(1e-12, float(values.max()) * 1e-10)
    return SL, SR, GL, vectors[:, keep] * np.sqrt(values[keep])[None, :]


def sparse_transmission(blocks, E, eta=0.0, disorder=None, contacts=None):
    """Independent sparse LU of the full block chain, projected onto open modes.

    This is the same finite Hamiltonian/self-energies as RGF, with no fitting.
    Hermitian positive lead broadening supplies a low-rank right-hand side.
    """
    import scipy.sparse as sparse
    from scipy.sparse.linalg import splu
    SL, SR, GL, rhs_block = contacts if contacts is not None else sparse_contacts(blocks, E)
    if not rhs_block.shape[1]:
        return 0.0
    hlist = list(blocks.onsite_by_block(disorder))
    N, B = blocks.N, len(hlist)
    A = sparse.block_diag([(E + 1j * eta) * sparse.eye(N) - h for h in hlist], format='csc')
    A += sparse.kron(sparse.diags(np.ones(B - 1), 1, shape=(B, B)), -blocks.V, format='csc')
    A += sparse.kron(sparse.diags(np.ones(B - 1), -1, shape=(B, B)), -blocks.V.conj().T, format='csc')
    A = A.tolil()
    A[:N, :N] -= SL
    A[-N:, -N:] -= SR
    rhs = np.zeros((N * B, rhs_block.shape[1]), complex)
    rhs[-N:] = rhs_block
    X = splu(A.tocsc()).solve(rhs)[:N]
    return float(np.trace(X.conj().T @ GL @ X).real)


def transmission(blocks, E, eta=1e-8, disorder=None, return_gamma=False):
    """Landauer transmission (sum over channels) through the block chain."""
    H0d = np.asarray(blocks.H0.todense(), dtype=complex)
    V = np.asarray(blocks.V.todense(), dtype=complex)
    N = blocks.N
    z = E + 1j * eta
    SL, SR = _lead_sigma(blocks, E)
    GL = 1j * (SL - SL.conj().T)
    GR = 1j * (SR - SR.conj().T)

    Hlist = list(blocks.onsite_by_block(disorder))
    B = len(Hlist)
    # Scalar parabolic bands have diagonal inter-slice V. Elementwise scaling
    # is exactly V† g V / G V and avoids two dense matrix products per slice.
    diag_v = np.diag(V)
    diagonal = np.count_nonzero(V - np.diag(diag_v)) == 0
    g_prev = None
    G1B = None
    for i, Hb in enumerate(Hlist):
        A = z * np.eye(N) - np.asarray(Hb.todense(), dtype=complex)
        if i == 0:
            A = A - SL
        else:
            A = A - (diag_v.conj()[:, None] * g_prev * diag_v[None, :]
                     if diagonal else V.conj().T @ g_prev @ V)
        if i == B - 1:
            A = A - SR
        g = sla.inv(A)
        if i == 0:
            G1B = g.copy()
        else:
            G1B = (G1B * diag_v[None, :] if diagonal else G1B @ V) @ g
        g_prev = g
    T = float(np.real(np.trace(GL @ G1B @ GR @ G1B.conj().T)))
    if return_gamma:
        return T, GL, GR, G1B
    return T


def count_modes(H0, V, E, p=1, a=1.0, nk=401, return_bands=False):
    """Number of propagating channels at E from the strip band structure.

    Crossings of E by the N bands over the block Brillouin zone, halved. This is
    an independent object from the RGF transmission: the gate that compares them
    is therefore a real test of the solver, not a tautology.
    """
    H0 = _dense(H0)
    V = _dense(V)
    N = H0.shape[0]
    ks = np.linspace(0.0, 2 * np.pi / (p * a), nk, endpoint=False)
    bands = np.empty((nk, N), dtype=float)
    for j, k in enumerate(ks):
        ph = np.exp(1j * k * p * a)
        bands[j] = np.linalg.eigvalsh(H0 + V * ph + V.conj().T * ph.conjugate())
    ev = bands - E
    sign = np.sign(ev)
    sign[sign == 0] = 1.0
    crossings = int(np.sum(sign[:-1] != sign[1:]))
    crossings += int(np.sum(sign[-1] != sign[0]))
    # a band that only touches E contributes one unpaired crossing: refuse to guess
    margin = float(np.min(np.abs(ev)))
    out = {"n_modes": crossings / 2.0, "crossings": crossings,
           "margin_E": margin, "nk": nk, "p": p, "a": a}
    if return_bands:
        out["bands"] = bands
        out["k"] = ks
    return out


def count_modes_sparse(H0, V, E, p=1, a=1.0, nk=45, k_eigs=48):
    """Chunked batched mode counter for large principal-layer blocks (512 < N <= 4096).

    Computes exact ordered subband eigenvalues in memory-bounded k-chunks without
    materializing the full (nk, N, N) tensor at once, preserving exact sign-change
    crossings and band-edge margin for double-grid stability checks.
    """
    H0 = _dense(H0)
    V = _dense(V)
    N = H0.shape[0]
    ks = np.linspace(0.0, 2 * np.pi / (p * a), nk, endpoint=False)
    ph = np.exp(1j * ks * p * a)[:, None, None]
    sign = np.empty((nk, N), dtype=np.int8)
    margin = np.inf
    chunk = max(1, min(16, 4096 // max(1, N)))
    for start in range(0, nk, chunk):
        stop = min(nk, start + chunk)
        phs = ph[start:stop]
        Hk = H0[None, :, :] + V[None, :, :] * phs + V.conj().T[None, :, :] * phs.conj()
        ev = np.linalg.eigvalsh(Hk) - float(E)
        s = np.where(ev < 0.0, -1, 1).astype(np.int8)
        sign[start:stop] = s
        margin = min(margin, float(np.min(np.abs(ev))))
    crossings = int(np.sum(sign[:-1] != sign[1:]))
    crossings += int(np.sum(sign[-1] != sign[0]))
    return {"n_modes": crossings / 2.0, "crossings": crossings,
            "margin_E": margin, "nk": nk, "p": p, "a": a, "method": "chunked_batched"}


def band_range(H0, V, p=1, a=1.0, nk=401):
    H0 = _dense(H0)
    V = _dense(V)
    ks = np.linspace(0.0, 2 * np.pi / (p * a), nk, endpoint=False)
    lo, hi = np.inf, -np.inf
    for k in ks:
        ph = np.exp(1j * k * p * a)
        e = np.linalg.eigvalsh(H0 + V * ph + V.conj().T * ph.conjugate())
        lo = min(lo, float(e.min()))
        hi = max(hi, float(e.max()))
    return lo, hi
