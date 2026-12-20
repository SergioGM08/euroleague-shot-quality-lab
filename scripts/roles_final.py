"""Roles oficiales (D16): mezcla de recuentos con k = 5. Asigna nombres ES/EN según el perfil
(no según el índice del componente, que es arbitrario) y guarda la asignación blanda."""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
from elsq.dmm import CountMixture, data_from_style  # noqa: E402
from elsq.style import ZONES  # noqa: E402

K = 5
OUT = ROOT / "reports" / "roles"
t = pd.read_parquet(OUT / "style_table.parquet"); d = data_from_style(t)
m = CountMixture(K, n_init=8, random_state=0).fit(d)
R = m.predict_proba(d)

sh = t[[f"n_{z}" for z in ZONES]].div(t.tiros, axis=0); sh.columns = ZONES
prof = pd.DataFrame({"aro": sh.aro, "zona": sh.zona, "media": sh.media,
                     "triple_esq": sh.triple_esq_der + sh.triple_esq_izq,
                     "triple": sh[[z for z in ZONES if z.startswith("triple")]].sum(axis=1),
                     "pct_asistidas": t.pct_asistidas, "ft_por_tiro": t.ft_por_tiro,
                     "pct_transicion": t.pct_transicion, "pct_segunda": t.pct_segunda,
                     "seg_posesion": t.seg_posesion})
lab = R.argmax(1)
mean = prof.groupby(lab).mean()

# Nombres por reglas sobre el perfil medio
names = {}
c = mean.triple.idxmin(); names[c] = ("Pívot finalizador", "Rim finisher")
c = mean.drop(list(names)).triple.idxmin(); names[c] = ("Interior con tiro", "Stretch big")
c = mean.drop(list(names)).pct_asistidas.idxmin(); names[c] = ("Exterior autocreador", "Self-creator")
c = mean.drop(list(names)).triple.idxmax(); names[c] = ("Especialista del triple", "Three-point specialist")
(c,) = [i for i in mean.index if i not in names]; names[c] = ("Tirador de triple y aro", "3-and-rim")
order = ["Exterior autocreador", "Especialista del triple", "Tirador de triple y aro", "Interior con tiro", "Pívot finalizador"]
new_id = {c: order.index(names[c][0]) for c in names}

out = t[["Season", "ID_PLAYER", "jugador", "equipo", "tiros"]].copy()
out["rol"] = [new_id[c] for c in lab]
out["rol_es"] = [names[c][0] for c in lab]
out["rol_en"] = [names[c][1] for c in lab]
out["prob_rol"] = R.max(1)
for c in names:
    out[f"p_rol_{new_id[c]}"] = R[:, c]
out.to_parquet(OUT / "roles_oficial.parquet", index=False)

summary = prof.groupby(out.rol.values).mean().round(3)
summary.insert(0, "rol_en", [order and names[[c for c in names if new_id[c] == i][0]][1] for i in summary.index])
summary.insert(0, "rol_es", [order[i] for i in summary.index])
summary["n"] = out.groupby("rol").size()
summary["prob_media"] = out.groupby("rol").prob_rol.mean().round(2)
summary.to_csv(OUT / "perfil_roles_oficial.csv")
print(summary.T.to_string())
print("Liga:", prof.mean().round(3).to_dict())
for i in range(K):
    tip = out[(out.rol == i) & (out.Season >= 2023)].sort_values("prob_rol", ascending=False).head(8)
    print(order[i], ":", ", ".join(f"{r.jugador} ({r.Season % 100}/{(r.Season + 1) % 100})" for r in tip.itertuples()))
print("Frontera (prob < 0,6):", int((out.prob_rol < 0.6).sum()), "de", len(out))
