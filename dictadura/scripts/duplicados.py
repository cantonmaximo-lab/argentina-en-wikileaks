"""Detecta documentos duplicados o casi duplicados (mismo documento en varias agencias o en varios PDF).

Texto de cada documento = todas sus páginas no retenidas, en orden. Normalización: minúsculas, sin tildes,
solo letras y dígitos (sin espacios), así los cortes de línea y la puntuación del OCR no cuentan.
  1. exacto: mismo hash (sha1) del texto normalizado completo.
  2. casi:   similitud > 0,9 (rapidfuzz ratio) entre las primeras 1.000 letras normalizadas.
     Candidatos por MinHash/LSH sobre 10-gramas de caracteres (16 bandas x 4); cada par se verifica con ratio.
Solo entran documentos con 300 o más caracteres normalizados.
Se agrupan los pares (unión-búsqueda). En cada grupo, el canónico es el que tiene más páginas legibles
(empate: más páginas, después agencia y archivo en orden alfabético); los demás quedan marcados como duplicados.

Entrada: documentos_meta.csv, paginas.csv.gz
Salida:  duplicados.csv (agencia, archivo, canon_agencia, canon_archivo, metodo, similitud, grupo)
Uso:     python duplicados.py
"""
import hashlib, re, unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

AQUI = Path(__file__).resolve().parent
UMBRAL, PRIMERAS, MIN_LARGO, K = 90.0, 1000, 300, 10
BANDAS, FILAS = 16, 4
CABLE = re.compile(r"PAGE\s*0?1\s*,?\s+([A-Z]{3,})\s+0*(\d{3,6})(?!\d)")
CONF_MIN, DIC_MIN = 45, 0.35


def norm(t):
    t = unicodedata.normalize("NFKD", str(t).lower())
    return re.sub(r"[^a-z0-9]", "", t.encode("ascii", "ignore").decode())


def main():
    d = pd.read_csv(AQUI / "documentos_meta.csv")
    p = pd.read_csv(AQUI / "paginas.csv.gz", usecols=["agencia", "archivo", "pagina", "retenida", "confianza", "palabras_dic", "texto"])
    p["legible"] = (p.confianza >= CONF_MIN) & (p.palabras_dic >= DIC_MIN)
    leg = p.groupby(["agencia", "archivo"]).legible.sum()
    p = p[p.retenida == 0].sort_values(["agencia", "archivo", "pagina"])
    txt = p.groupby(["agencia", "archivo"]).texto.apply(lambda s: norm(" ".join(s.fillna(""))))
    d["k"] = list(zip(d.agencia, d.archivo))
    d["n"] = d.k.map(txt).fillna("")
    d["leg"] = d.k.map(leg).fillna(0)
    c = d[d.n.str.len() >= MIN_LARGO].reset_index(drop=True)
    # número de cable en la primera página ("PAGE 01 BUENOS 02845"), normalizado
    p1 = p[p.pagina == p.groupby(["agencia", "archivo"]).pagina.transform("min")].set_index(["agencia", "archivo"]).texto
    def num(k):
        m = CABLE.search(str(p1.get(k, "")))
        return (m.group(1).upper() + str(int(m.group(2)))) if m else None
    c["num"] = c.k.map(num)
    print(f"{len(d)} documentos; {len(c)} con texto suficiente para comparar")

    pares = {}
    # 1. exactos
    h = c.n.map(lambda s: hashlib.sha1(s.encode()).hexdigest())
    for _, g in c.groupby(h):
        idx = list(g.index)
        for j in idx[1:]:
            pares[(idx[0], j)] = ("exacto", 100.0)
    # 2. casi duplicados: MinHash sobre las primeras 1000 letras
    pre = c.n.str[:PRIMERAS]
    rng = np.random.default_rng(20261210)
    P = (1 << 61) - 1
    a = rng.integers(1, P, BANDAS * FILAS, dtype=np.int64).astype(object)
    b = rng.integers(0, P, BANDAS * FILAS, dtype=np.int64).astype(object)
    A, B = np.array(a, dtype=np.uint64), np.array(b, dtype=np.uint64)
    firmas = np.zeros((len(c), BANDAS * FILAS), dtype=np.uint64)
    for i, s in enumerate(pre):
        sh = np.array([int(hashlib.md5(s[j:j + K].encode()).hexdigest()[:15], 16) for j in range(len(s) - K + 1)], dtype=np.uint64)
        firmas[i] = ((sh[:, None] * A[None, :] + B[None, :]) % np.uint64(P)).min(axis=0)
    cand = set()
    for bnd in range(BANDAS):
        cubos = defaultdict(list)
        for i, f in enumerate(firmas[:, bnd * FILAS:(bnd + 1) * FILAS]):
            cubos[f.tobytes()].append(i)
        for v in cubos.values():
            if 1 < len(v) <= 300:
                cand.update((v[x], v[y]) for x in range(len(v)) for y in range(x + 1, len(v)))
    crudos = 0
    for i, j in cand:
        if (i, j) in pares:
            continue
        r = fuzz.ratio(pre[i], pre[j])
        if r <= UMBRAL:
            continue
        crudos += 1
        # confirmación: en los cables el encabezado (listas de distribución) llena las primeras 1000 letras;
        # si los dos tienen número de cable y difiere, o si el cuerpo (letras 1000-4000) no se parece, no es el mismo documento
        ni, nj = c.num[i], c.num[j]
        if ni and nj and ni != nj:
            continue
        ci, cj = c.n[i][PRIMERAS:4 * PRIMERAS], c.n[j][PRIMERAS:4 * PRIMERAS]
        if min(len(ci), len(cj)) >= 500 and fuzz.ratio(ci, cj) < 80:
            continue
        pares[(i, j)] = ("primeras 1000 letras", round(r, 1))
    print(f"candidatos LSH: {len(cand)}; pares con primeras 1000 letras > 0,9: {crudos}; confirmados (más exactos): {len(pares)}")

    # grupos
    padre = list(range(len(c)))
    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]; x = padre[x]
        return x
    for i, j in pares:
        padre[raiz(i)] = raiz(j)
    grupos = defaultdict(list)
    for i, j in pares:
        grupos[raiz(i)] += [i, j]
    filas = []
    for gid, (r, miembros) in enumerate(sorted(grupos.items())):
        m = sorted(set(miembros), key=lambda x: (-c.leg[x], -c.paginas[x], c.agencia[x], c.archivo[x]))
        can = m[0]
        for x in m[1:]:
            met, sim = pares.get((min(x, can), max(x, can))) or next(v for k, v in pares.items() if x in k)
            filas.append(dict(agencia=c.agencia[x], archivo=c.archivo[x], canon_agencia=c.agencia[can],
                              canon_archivo=c.archivo[can], metodo=met, similitud=sim, grupo=gid,
                              paginas=int(c.paginas[x])))
    out = pd.DataFrame(filas, columns=["agencia", "archivo", "canon_agencia", "canon_archivo", "metodo", "similitud", "grupo", "paginas"])
    out.to_csv(AQUI / "duplicados.csv", index=False, encoding="utf-8")
    entre = (out.agencia != out.canon_agencia).sum() if len(out) else 0
    print(f"{len(grupos)} grupos; {len(out)} documentos marcados como duplicados ({entre} entre agencias distintas); "
          f"{out.paginas.sum() if len(out) else 0} páginas")
    print(out.groupby(["agencia", "canon_agencia"]).size().sort_values(ascending=False).head(15).to_string() if len(out) else "")


if __name__ == "__main__":
    main()
