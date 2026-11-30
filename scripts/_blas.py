"""Pin BLAS to one thread, before numpy is imported.

Our matrices are small (tens to a few hundred rows). OpenBLAS on a 20-core node
spends more time in thread barriers than in arithmetic: a 128x128 QR takes 2.6 ms
single-threaded and about 1 s at 64 threads (measured on this machine), which
turned a 0.6 s Lyapunov sweep into 143 s. Parallelism in this skill comes from
joblib *processes* (ensemble --jobs), so each process wants one BLAS thread.

Import this module before anything that pulls in numpy; override with
KP_BLAS_THREADS=4 if you have genuinely large dense work.
"""
import os

_n = os.environ.get("KP_BLAS_THREADS", "1")
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, _n)
