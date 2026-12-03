"""Banco 2D (uso: python banco_alpha_2d.py salida.json): α del histograma P(BHF, ΔEQ) con verdad conocida, fuera de malla.

Verdad en malla fina (0.25 T × 0.01 mm/s) y ajuste en malla gruesa (2 T × 0.1
mm/s): no es un crimen inverso exacto. Métrica: W1 de las marginales,
normalizada por la σ verdadera de cada eje (suma de las dos).
"""
import json, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
import core.blas_threads  # noqa
import numpy as np
import mossbauer_distribution as md

V = np.linspace(-10, 10, 256)
BF = np.arange(10.125, 60, 0.25)
QF = np.arange(-0.795, 0.8, 0.01)
GRID = dict(bmin=15, bmax=55, nbins_bhf=21, qmin=-0.6, qmax=0.6, nbins_quad=13)
ALPHAS = np.logspace(-2, 8, 21)
COUNTS = (1e4, 1e5, 1e6, 1e7)
GAMMA = 0.30


def gauss(B, Q, mb, mq, sb, sq, rho=0.0):
    zb, zq = (B - mb) / sb, (Q - mq) / sq
    return np.exp(-(zb**2 - 2*rho*zb*zq + zq**2) / (2*(1 - rho**2)))


CASES = {
    "G1": [(1.0, 30, 0.0, 3.0, 0.15, 0.0)],
    "G2_rho": [(1.0, 32, 0.05, 4.0, 0.20, 0.7)],
    "B1_bimodal": [(0.6, 24, -0.15, 2.5, 0.10, 0.0), (0.4, 44, 0.20, 2.0, 0.10, 0.0)],
    "N1_estrecha": [(1.0, 33, 0.0, 1.2, 0.06, 0.0)],
    "A1_ancha": [(1.0, 35, 0.0, 6.0, 0.25, -0.4)],
}


def w1(xa, pa, xb, pb):
    pa = np.maximum(pa, 0); pa = pa / pa.sum(); pb = pb / pb.sum()
    x = np.union1d(xa, xb)
    fa = np.array([pa[xa <= t].sum() for t in x]); fb = np.array([pb[xb <= t].sum() for t in x])
    return float(np.sum(np.abs(fa - fb)[:-1] * np.diff(x)))


def rough2d(w):
    w = np.asarray(w, float)
    return float(np.sqrt(np.sum(np.diff(w, 2, axis=0)**2) + np.sum(np.diff(w, 2, axis=1)**2)))


def main(out):
    K = md.build_bhf_quad_distribution_kernel(V, BF, QF, gamma=GAMMA)
    B, Q = np.meshgrid(BF, QF, indexing="ij")
    rows = []
    for cid, comps in CASES.items():
        P = sum(a * gauss(B, Q, *p) for a, *p in comps); P /= P.sum()
        pb_t, pq_t = P.sum(1), P.sum(0)
        sb = np.sqrt(np.sum(pb_t * (BF - np.sum(pb_t*BF))**2))
        sq = np.sqrt(np.sum(pq_t * (QF - np.sum(pq_t*QF))**2))
        absn = K @ P.ravel(); absn = 0.10 * absn / absn.max()
        for n in COUNTS:
            for seed in (1, 2):
                rng = np.random.default_rng(hash((cid, n, seed)) & 0xFFFFFFF)
                c = rng.poisson(n * (1 - absn)); y = c / n; s = np.sqrt(np.maximum(c, 1)) / n
                res = []
                for a in ALPHAS:
                    r = md.fit_bhf_quad_distribution(V, y, gamma=GAMMA, alpha_bhf=float(a),
                                                     sigma=s, compute_effective_dof=False, **GRID)
                    w = np.asarray(r.weights, float).reshape(r.bhf_centers.size, r.quad_centers.size)
                    m = (w1(r.bhf_centers, w.sum(1), BF, pb_t) / sb
                         + w1(r.quad_centers, w.sum(0), QF, pq_t) / sq)
                    rr = r.residuals / s
                    res.append((float(a), m, float(rr @ rr) / y.size, float(np.linalg.norm(rr)),
                                rough2d(w), float(np.linalg.norm(np.diff(w.ravel(), 2)))))
                arr = np.array(res)
                ch = md.choose_alpha(arr[:, 0], arr[:, 3], arr[:, 4], arr[:, 2], y.size)
                ch_old = md.choose_alpha(arr[:, 0], arr[:, 3], arr[:, 5], arr[:, 2], y.size)
                ib = int(np.argmin(arr[:, 1]))
                i3 = int(np.argmin(abs(np.log10(arr[:, 0]) - 3)))
                rows.append({"case": cid, "counts": n, "seed": seed, "alphas": arr[:, 0].tolist(),
                             "metric": arr[:, 1].tolist(), "chi2r": arr[:, 2].tolist(),
                             "best": ib, "choose": ch["index"], "rule": ch["rule"],
                             "corner": ch["corner"], "choose_ravel": ch_old["index"], "a3": i3})
                print(f"{cid:12s} N={n:7.0e} s{seed} best α={arr[ib,0]:8.2g} m={arr[ib,1]:.3f} | "
                      f"auto α={arr[ch['index'],0]:8.2g} ({ch['rule'][:9]}) m={arr[ch['index'],1]:.3f} | "
                      f"ravel α={arr[ch_old['index'],0]:8.2g} m={arr[ch_old['index'],1]:.3f} | "
                      f"1e3 m={arr[i3,1]:.3f}", flush=True)
    json.dump(rows, open(out, "w"))


if __name__ == "__main__":
    main(sys.argv[1])
