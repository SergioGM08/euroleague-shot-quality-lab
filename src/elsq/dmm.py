"""Mezcla de recuentos para los roles de juego (D16, en prueba).

Cada componente k es un "rol" con su propio modelo de recuentos. Dentro de cada rol, los bloques
se suponen independientes ("independencia local", como en el análisis de clases latentes):

- Zonas de tiro (8 recuentos):        Dirichlet-multinomial(N_j, alpha_k)        (Holmes et al., 2012)
- Canastas asistidas / canastas:      beta-binomial(canastas_j, a_k, b_k)
- Tiros en transición / tiros:        beta-binomial(tiros_j, a_k, b_k)
- Segundas oportunidades / tiros:     beta-binomial(tiros_j, a_k, b_k)
- Tiros libres:                       binomial negativa con media mu_k * tiros_j y forma r_k
- Mediana de segundos de posesión:    normal(m_k, s_k)

Ventajas frente a CLR + PCA + GMM: los ceros no necesitan tratamiento, y cada jugador pesa según
su número de tiros (un 0 % con 100 tiros es menos informativo que con 500). Se ajusta por EM.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln, logsumexp

ZONE_COLS = ["n_aro", "n_zona", "n_media", "n_triple_esq_der", "n_triple_45_der",
             "n_triple_frontal", "n_triple_45_izq", "n_triple_esq_izq"]


def data_from_style(t, blocks=("zonas", "asist", "trans", "seg", "tl", "pos")):
    tiros = t["tiros"].to_numpy(float)
    can = t["canastas"].to_numpy(float)
    d = {"blocks": blocks, "N": tiros}
    d["zonas"] = t[ZONE_COLS].to_numpy(float)
    d["asist"] = (np.round(t["pct_asistidas"].to_numpy() * can), can)
    d["trans"] = (np.round(t["pct_transicion"].to_numpy() * tiros), tiros)
    d["seg"] = (np.round(t["pct_segunda"].to_numpy() * tiros), tiros)
    d["tl"] = (t["tiros_libres"].to_numpy(float), tiros)
    d["pos"] = t["seg_posesion"].to_numpy(float)
    return d


def subset(d, idx):
    out = {"blocks": d["blocks"], "N": d["N"][idx], "zonas": d["zonas"][idx], "pos": d["pos"][idx]}
    for b in ("asist", "trans", "seg", "tl"):
        out[b] = (d[b][0][idx], d[b][1][idx])
    return out


# ---------- log-verosimilitudes por jugador (sin términos constantes que no dependen de los parámetros) ----------
def ll_dm(X, alpha):
    N = X.sum(1)
    A = alpha.sum()
    return gammaln(A) - gammaln(N + A) + (gammaln(X + alpha) - gammaln(alpha)).sum(1)


def ll_bb(y, n, a, b):
    return gammaln(y + a) + gammaln(n - y + b) - gammaln(n + a + b) + gammaln(a + b) - gammaln(a) - gammaln(b)


def ll_nb(y, e, mu, r):
    m = mu * e
    return gammaln(y + r) - gammaln(r) + r * np.log(r / (r + m)) + y * np.log(m / (r + m))


def ll_norm(x, m, s):
    return -0.5 * np.log(2 * np.pi * s**2) - 0.5 * ((x - m) / s) ** 2


def const_terms(d):
    """Términos combinatorios (no dependen de los parámetros) para que la verosimilitud sea la real."""
    c = np.zeros(len(d["N"]))
    if "zonas" in d["blocks"]:
        X = d["zonas"]
        c += gammaln(X.sum(1) + 1) - gammaln(X + 1).sum(1)
    for b in ("asist", "trans", "seg"):
        if b in d["blocks"]:
            y, n = d[b]
            c += gammaln(n + 1) - gammaln(y + 1) - gammaln(n - y + 1)
    if "tl" in d["blocks"]:
        c -= gammaln(d["tl"][0] + 1)
    return c


def comp_ll(d, p):
    ll = np.zeros(len(d["N"]))
    if "zonas" in d["blocks"]:
        ll += ll_dm(d["zonas"], p["zonas"])
    for b in ("asist", "trans", "seg"):
        if b in d["blocks"]:
            ll += ll_bb(*d[b], *p[b])
    if "tl" in d["blocks"]:
        ll += ll_nb(*d["tl"], *p["tl"])
    if "pos" in d["blocks"]:
        ll += ll_norm(d["pos"], *p["pos"])
    return ll


# ---------- paso M: máxima verosimilitud ponderada de cada bloque ----------
def _fit(fun, x0):
    r = minimize(fun, x0, method="L-BFGS-B", bounds=[(-8, 9)] * len(x0))
    return np.exp(r.x)


def m_step(d, w, p_old=None):
    p = {}
    if "zonas" in d["blocks"]:
        X = d["zonas"]
        x0 = np.log(p_old["zonas"]) if p_old else np.log((w @ X) / w.sum() / d["N"].mean() * 20 + 1e-3)
        p["zonas"] = _fit(lambda la: -(w * ll_dm(X, np.exp(la))).sum(), x0)
    for b in ("asist", "trans", "seg"):
        if b in d["blocks"]:
            y, n = d[b]
            x0 = np.log(p_old[b]) if p_old else np.log([(w @ y) / (w @ n) * 30 + 1e-3, (1 - (w @ y) / (w @ n)) * 30 + 1e-3])
            p[b] = _fit(lambda la: -(w * ll_bb(y, n, *np.exp(la))).sum(), x0)
    if "tl" in d["blocks"]:
        y, e = d["tl"]
        x0 = np.log(p_old["tl"]) if p_old else np.log([(w @ y) / (w @ e), 10.0])
        p["tl"] = _fit(lambda la: -(w * ll_nb(y, e, *np.exp(la))).sum(), x0)
    if "pos" in d["blocks"]:
        x = d["pos"]
        m = (w @ x) / w.sum()
        s = np.sqrt((w @ (x - m) ** 2) / w.sum()) + 1e-3
        p["pos"] = (m, s)
    return p


def n_params(blocks, k):
    per = {"zonas": 8, "asist": 2, "trans": 2, "seg": 2, "tl": 2, "pos": 2}
    return k * sum(per[b] for b in blocks) + (k - 1)


class CountMixture:
    def __init__(self, k, max_iter=300, tol=1e-6, n_init=5, random_state=0):
        self.k, self.max_iter, self.tol, self.n_init, self.rs = k, max_iter, tol, n_init, random_state

    def _run(self, d, R):
        params = None
        prev = -np.inf
        for it in range(self.max_iter):
            pi = R.mean(0) + 1e-12
            params = [m_step(d, R[:, j], params[j] if params else None) for j in range(self.k)]
            L = np.column_stack([comp_ll(d, params[j]) for j in range(self.k)]) + np.log(pi)
            tot = logsumexp(L, axis=1)
            R = np.exp(L - tot[:, None])
            ll = tot.sum()
            if ll - prev < self.tol * abs(ll):
                break
            prev = ll
        return ll, params, R.mean(0), R

    def fit(self, d, init_labels=None):
        rng = np.random.default_rng(self.rs)
        n = len(d["N"])
        best = None
        inits = []
        if init_labels is not None:
            R0 = np.full((n, self.k), 0.02)
            R0[np.arange(n), init_labels] = 1.0
            inits.append(R0 / R0.sum(1, keepdims=True))
        while len(inits) < self.n_init:
            inits.append(rng.dirichlet(np.ones(self.k) * 0.3, size=n))
        for R0 in inits:
            res = self._run(d, R0)
            if best is None or res[0] > best[0]:
                best = res
        ll, self.params_, self.weights_, R = best
        self.loglik_ = ll + const_terms(d).sum()
        self.bic_ = -2 * self.loglik_ + n_params(d["blocks"], self.k) * np.log(n)
        return self

    def predict_proba(self, d):
        L = np.column_stack([comp_ll(d, self.params_[j]) for j in range(self.k)]) + np.log(self.weights_)
        return np.exp(L - logsumexp(L, axis=1)[:, None])

    def predict(self, d):
        return self.predict_proba(d).argmax(1)
