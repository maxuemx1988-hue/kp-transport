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


def surface_green_decimation(H0, V, E, eta=1e-6, side="R", tol=1e-12, max_iter=256):
    """Sancho-Rubio decimation of a semi-infinite principal-layer surface GF.

    This fallback is especially useful for a valid crystal cut with rank-deficient
    H01, where the generalized QEP has infinite roots. eta is a numerical retarded
    regulator and is recorded by principal_layer.py; it is not part of the device H.
    """
    H0 = np.asarray(H0, dtype=complex)
    V = np.asarray(V, dtype=complex)
    if H0.ndim != 2 or H0.shape[0] != H0.shape[1] or V.shape != H0.shape:
        raise ValueError("surface decimation requires equal square H00/H01 matrices")
    if side not in ("L", "R") or not np.isfinite(eta) or eta <= 0:
        raise ValueError("surface decimation requires side L/R and finite eta>0")
    alpha = V.copy() if side == "R" else V.conj().T.copy()
    beta = V.conj().T.copy() if side == "R" else V.copy()
    z = (complex(E) + 1j * float(eta)) * np.eye(H0.shape[0], dtype=complex)
    bulk = H0.copy()
    surface = H0.copy()
    eye = np.eye(H0.shape[0], dtype=complex)
    for _ in range(int(max_iter)):
        g = sla.solve(z - bulk, eye, assume_a="gen")
        alpha_g_beta = alpha @ g @ beta
        beta_g_alpha = beta @ g @ alpha
        surface += alpha_g_beta
        bulk += alpha_g_beta + beta_g_alpha
        alpha_new = alpha @ g @ alpha
        beta_new = beta @ g @ beta
        alpha, beta = alpha_new, beta_new
        if sla.norm(alpha) + sla.norm(beta) <= tol * max(1.0, sla.norm(bulk), sla.norm(surface)):
            result = sla.solve(z - surface, eye, assume_a="gen")
            if not np.isfinite(result).all():
                raise ValueError("surface decimation returned non-finite Green function")
            return result
    raise RuntimeError(f"surface Green-function decimation did not converge in {max_iter} iterations")


def _qep_selfenergy(H0, V, E, side="R", eps=1e-8):
    """Exact QEP self-energy; raise if its finite-mode basis is unusable."""
    H0 = np.asarray(H0, dtype=complex)
    V = np.asarray(V, dtype=complex)
    N = H0.shape[0]
    lam, phi = _qep(H0, V, E)
    if phi.shape[1] < N:
        raise RuntimeError(f"QEP found {phi.shape[1]} finite modes, need {N}: "
                           "inter-block hopping is rank deficient")
    vel = _velocity(lam, phi, V)
    on_circle = np.abs(np.abs(lam) - 1.0) < 1e-6
    if side == "R":
        keep = (np.abs(lam) < 1.0 - eps) | (on_circle & (vel > 0))
    else:
        keep = (np.abs(lam) > 1.0 + eps) | (on_circle & (vel < 0))
    idx = np.where(keep)[0]
    if len(idx) != N:
        order = np.argsort(np.abs(lam) - 1.0)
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
    if not np.isfinite(Pinv).all() or not np.isfinite(L).all():
        raise RuntimeError(f"QEP modes are non-finite at E={E}")
    if side == "R":
        sigma = V @ P @ np.diag(L) @ Pinv
    else:
        sigma = V.conj().T @ P @ np.diag(1.0 / L) @ Pinv
    if not np.isfinite(sigma).all():
        raise RuntimeError(f"QEP self-energy is non-finite at E={E}")
    gamma = 1j * (sigma - sigma.conj().T)
    gamma_values = sla.eigvalsh((gamma + gamma.conj().T) * 0.5)
    if gamma_values.min(initial=0.0) < -1e-7 * max(1.0, float(np.max(np.abs(gamma_values), initial=0.0))):
        raise RuntimeError(f"QEP selected non-retarded modes on side {side} at E={E}")
    return sigma


def lead_selfenergy_with_info(H0, V, E, side="R", eps=1e-8, decimation_eta=1e-6):
    """QEP first, with documented Sancho-Rubio fallback for defective modal bases."""
    try:
        return _qep_selfenergy(H0, V, E, side, eps), {"method": "qep", "eta": 0.0}
    except (np.linalg.LinAlgError, RuntimeError, ValueError, FloatingPointError) as qep_error:
        gs = surface_green_decimation(H0, V, E, eta=decimation_eta, side=side)
        V = np.asarray(V, dtype=complex)
        coupling = V.conj().T if side == "L" else V
        sigma = coupling @ gs @ coupling.conj().T
        if not np.isfinite(sigma).all():
            raise RuntimeError(f"QEP failed ({qep_error}); decimation self-energy is non-finite") from qep_error
        return sigma, {"method": "sancho_rubio_decimation", "eta": float(decimation_eta),
                       "qep_fallback_reason": f"{type(qep_error).__name__}: {qep_error}"}


def lead_selfenergy(H0, V, E, side="R", eps=1e-8):
    """Retarded surface self-energy; stable QEP with decimation fallback."""
    sigma, _ = lead_selfenergy_with_info(H0, V, E, side, eps)
    return sigma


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


def selfenergy_from_with_info(H0, V, E, Vc, side="R"):
    """Return (interface self-energy, solver method metadata).

    If Vc differs from the lead's own inter-cell hopping V, express the contact
    through the lead surface Green function. This legacy transformation requires
    invertible V; if V is singular, preserve honesty and refuse that contact setup.
    """
    S0, info = lead_selfenergy_with_info(H0, V, E, side)
    if Vc is None:
        return S0, info
    V = np.asarray(V, dtype=complex)
    Vc = np.asarray(Vc, dtype=complex)
    if Vc.shape == V.shape and np.allclose(Vc, V, rtol=1e-12, atol=1e-14):
        return S0, info
    try:
        Vinv = np.linalg.inv(V)
    except np.linalg.LinAlgError as exc:
        raise SystemExit(
            f"lead interface coupling needs the lead's own hopping V to be invertible "
            f"({exc}); declare leads.coupling = 'lead' or 'device' with matching hoppings"
        ) from exc
    if side == "R":
        A = Vc @ Vinv
        return A @ S0 @ A.conj().T, info
    A = Vinv @ Vc
    return A.conj().T @ S0 @ A, info


def selfenergy_from(H0, V, E, Vc, side="R"):
    sigma, _ = selfenergy_from_with_info(H0, V, E, Vc, side)
    return sigma


def self_energies_with_info(H0, V, E, Vc=None):
    left, left_info = selfenergy_from_with_info(H0, V, E, Vc, "L")
    right, right_info = selfenergy_from_with_info(H0, V, E, Vc, "R")
    return (left, right), {"left": left_info, "right": right_info}


def self_energies(H0, V, E, Vc=None):
    return self_energies_with_info(H0, V, E, Vc)[0]
