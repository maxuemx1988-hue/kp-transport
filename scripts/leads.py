"""Lead modes and surface self-energies by the quadratic eigenproblem (QEP).

No decimation, no artificial absorption: the lead is solved exactly from

    (lambda^2 V + lambda (H0 - E) + V^dag) phi = 0

whose 2N roots are the Bloch factors of the N bands (right- and left-going /
decaying).  Retarded self-energies:

    Sigma_R = V   Phi Lambda   Phi^-1     (|lambda|<=1, v>0 on the unit circle)
    Sigma_L = V^dag Phi Lambda^-1 Phi^-1  (|lambda|>=1, v<0 on the unit circle)

and G^r = (E - H - Sigma)^-1 with E -> E + i0+.  This is what makes the clean
limit T = g*N_modes an identity rather than an approximation, so `check_clean`
can use eta=0 and still demand 1e-3.
"""
from __future__ import annotations

import _blas  # noqa: F401  (pins BLAS threads; must precede numpy)
import numpy as np
import scipy.linalg as sla


def _qep(H0, V, E):
    """Return (lambda, phi) for all finite roots of the QEP."""
    N = H0.shape[0]
    A = np.block([[np.zeros((N, N), dtype=complex), np.eye(N)],
                  [-V.conj().T, E * np.eye(N) - H0]])
    B = np.block([[np.eye(N), np.zeros((N, N), dtype=complex)],
                  [np.zeros((N, N), dtype=complex), V]])
    w, vec = sla.eig(A, B)
    lam, phi = [], []
    for i, wi in enumerate(w):
        if not np.isfinite(wi) or abs(wi) > 1e8:
            continue
        v = vec[:N, i]
        n = np.linalg.norm(v)
        if n < 1e-12 or not np.all(np.isfinite(v)):
            continue
        lam.append(complex(wi))
        phi.append(v / n)
    return np.asarray(lam), np.asarray(phi).T


def _velocity(lam, phi, V):
    """v = -2 Im(phi^dag V lambda phi) / (phi^dag phi): dE/dk of the mode."""
    num = np.einsum("in,ij,jn->n", phi.conj(), V, phi * lam[None, :])
    den = np.einsum("in,in->n", phi.conj(), phi)
    return -2.0 * np.imag(num / den)


def lead_selfenergy(H0, V, E, side="R", eps=1e-8):
    """Retarded surface self-energy of a semi-infinite lead."""
    H0 = np.asarray(H0, dtype=complex)
    V = np.asarray(V, dtype=complex)
    N = H0.shape[0]
    lam, phi = _qep(H0, V, E)
    if phi.shape[1] < N:
        raise RuntimeError(f"QEP found {phi.shape[1]} finite modes, need {N}: "
                           f"the inter-block coupling V is singular. Use a coarser "
                           f"block (larger p) or the Kwant backend.")
    vel = _velocity(lam, phi, V)
    on_circle = np.abs(np.abs(lam) - 1.0) < 1e-6
    if side == "R":
        keep = (np.abs(lam) < 1.0 - eps) | (on_circle & (vel > 0))
    else:
        keep = (np.abs(lam) > 1.0 + eps) | (on_circle & (vel < 0))
    idx = np.where(keep)[0]
    if len(idx) != N:
        order = np.argsort(np.abs(lam) - 1.0)
        # deterministic fallback: take the N most-decaying on the requested side
        idx = order[:N] if side == "R" else order[::-1][:N]
        if len(idx) != N:
            raise RuntimeError(f"cannot select {N} lead modes (got {len(idx)})")
    L = lam[idx]
    P = phi[:, idx]
    try:
        Pinv = np.linalg.inv(P)
    except np.linalg.LinAlgError as exc:
        raise RuntimeError(f"lead eigenvector matrix is singular ({exc}); "
                           f"the QEP is ill-conditioned at E={E}") from exc
    if side == "R":
        return V @ P @ np.diag(L) @ Pinv
    return V.conj().T @ P @ np.diag(1.0 / L) @ Pinv


def propagating_modes(H0, V, E, side="R", eps=1e-6):
    """Propagating (=on the unit circle) modes of one lead, with velocities.

    Returns u (N x M, unit-normalised columns), v (M,) group velocities and
    lam (M,) Bloch factors. `side="R"` keeps v > 0 (right-going), `side="L"`
    keeps v < 0. These are the modes an S-matrix is written in; the identity
    i(Sigma - Sigma^dag) = sum_j v_j u_j u_j^dag is what makes the mode-basis
    transmission agree with the trace formula (andreev.py checks it).
    """
    H0 = np.asarray(H0, dtype=complex)
    V = np.asarray(V, dtype=complex)
    lam, phi = _qep(H0, V, E)
    vel = _velocity(lam, phi, V)
    on_circle = np.abs(np.abs(lam) - 1.0) < eps
    keep = on_circle & ((vel > 0) if side == "R" else (vel < 0))
    idx = np.where(keep)[0]
    order = np.argsort(-vel[idx]) if side == "R" else np.argsort(vel[idx])
    idx = idx[order]
    return {"lam": lam[idx], "u": phi[:, idx], "v": vel[idx],
            "n": int(len(idx)), "side": side}


def selfenergy_from(H0, V, E, Vc, side="R"):
    """Self-energy of a lead whose interface hopping is *not* its own hopping.

    `lead_selfenergy` gives Sigma0 = V g V^dag (right) or V^dag g V (left), i.e. the
    coupling is the lead's own inter-cell hopping V.  When the contact bond Vc differs
    (lead and central region are different materials, or the interface bond is a
    declared mixture), the same surface Green's function gives

        right: Sigma = Vc g Vc^dag = A Sigma0 A^dag,   A = Vc V^-1
        left : Sigma = Vc^dag g Vc = A^dag Sigma0 A,   A = V^-1 Vc

    which reduces to Sigma0 for Vc = V.  V must be invertible (a hopping matrix is);
    if it is not, there is no way to separate g from Sigma and the CASE is refused
    rather than silently using the lead's own coupling.
    """
    S0 = lead_selfenergy(H0, V, E, side)
    if Vc is None:
        return S0
    V = np.asarray(V, dtype=complex)
    Vc = np.asarray(Vc, dtype=complex)
    try:
        Vinv = np.linalg.inv(V)
    except np.linalg.LinAlgError as exc:
        raise SystemExit(
            f"lead interface coupling needs the lead's own hopping V to be invertible "
            f"({exc}); declare leads.coupling = 'lead' or 'device' with matching hoppings"
        ) from exc
    if side == "R":
        A = Vc @ Vinv
        return A @ S0 @ A.conj().T
    A = Vinv @ Vc
    return A.conj().T @ S0 @ A


def self_energies(H0, V, E, Vc=None):
    return (selfenergy_from(H0, V, E, Vc, "L"), selfenergy_from(H0, V, E, Vc, "R"))
