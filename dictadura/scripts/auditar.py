"""Auditoría de datos del proyecto (se puede volver a correr; no modifica datos fuente).

Chequeos (los números siguen AUDITORIA.md):
  C   esquemas, ids, huérfanos y totales JSON del sitio = CSV fuente
  B1  denominadores: % de páginas retenidas por año con su base; años con menos de 500 páginas
  B2  duplicados (de fase2/duplicados.csv) y su efecto en la línea de tiempo y los retratos
  B4  acuerdo de tipo y emisor con desclasificados.org.ar, por agencia, con intervalo de Wilson 95%
  B5  muestra de alias (semilla 20261210) clasificada por reglas -> retratos/validacion_alias.csv
  B6  léxico: cada palabra en 3+ documentos y 2+ agencias
  B7  calidad del OCR por agencia
  B8  verbos causales o valorativos en el texto del sitio
  B9  ética: perfiles de las figuras y figuras agregadas por frecuencia
Salida: auditoria/resultados.json, denominadores.csv, validacion_campos.csv, ../retratos/validacion_alias.csv
Uso: python auditar.py            (todo)
     python auditar.py --sin-alias  (no rehace la muestra de alias: conserva la revisión de Max)
"""
import csv, gzip, json, math, random, re, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
F2, RET, DAT = RAIZ / "fase2", RAIZ / "retratos", RAIZ / "sitio" / "datos"
sys.path.insert(0, str(F2))
import metadatos as M  # noqa: E402  (reglas de fase2: cruce y normalización de emisores)

SEMILLA, N_ALIAS, BASE_MIN = 20261210, 10, 500
CONF_MIN, DIC_MIN = 45, 0.35
DORG = "desclasificados.org.ar"
R = {}           # resultados
FALLAS = []      # chequeos que no pasan


def chequear(nombre, ok, detalle=""):
    R.setdefault("chequeos", []).append(dict(chequeo=nombre, ok=bool(ok), detalle=str(detalle)))
    if not ok:
        FALLAS.append(f"{nombre}: {detalle}")


def wilson(k, n, z=1.96):
    if not n:
        return (None, None, None)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(100 * p, 1), round(100 * (c - h), 1), round(100 * (c + h), 1))


def sin_tildes(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()


# ------------------------------------------------------------------ carga
meta = pd.read_csv(F2 / "documentos_meta.csv")
pag = pd.read_csv(F2 / "paginas.csv.gz", usecols=["agencia", "archivo", "pagina", "estado", "confianza", "palabras_dic", "retenida"])
docs = json.loads(gzip.decompress((DAT / "docs.json.gz").read_bytes()))
D = pd.DataFrame(docs)
dups = pd.read_csv(F2 / "duplicados.csv")
rj = json.loads((DAT / "retratos.json").read_text(encoding="utf-8"))
res = pd.read_csv(RET / "resumen.csv", encoding="utf-8-sig")
men = pd.read_csv(RET / "menciones.csv.gz")
lex = pd.read_csv(RET / "lexico.csv", encoding="utf-8-sig")
indice = json.loads((DAT / "indice.json").read_text(encoding="utf-8"))

# ------------------------------------------------------------------ C. esquemas y totales
tipos = {"paginas": "int64", "paginas_retenidas": "int64", "paginas_calidad_baja": "int64", "menciona_argentina": "int64"}
chequear("C1 tipos de columna (documentos_meta)", all(str(meta[c].dtype) == t for c, t in tipos.items()),
         {c: str(meta[c].dtype) for c in tipos})
chequear("C2 (agencia, archivo) único", not meta.duplicated(["agencia", "archivo"]).any(), meta.duplicated(["agencia", "archivo"]).sum())
chequear("C3 ids del sitio únicos", D.id.is_unique, len(D) - D.id.nunique())
chequear("C4 páginas retenidas y de calidad baja <= páginas",
         ((meta.paginas_retenidas <= meta.paginas) & (meta.paginas_calidad_baja <= meta.paginas)).all(), "")
fmt = meta.fecha_doc.dropna().astype(str)
mal = fmt[~fmt.str.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?")]
chequear("C5 formato de fecha AAAA[-MM[-DD]]", mal.empty, list(mal.head(5)))
anio = pd.to_numeric(fmt.str[:4])
fuera = meta.loc[fmt.index][(anio < 1970) | (anio > 1990)]
R["fechas_fuera_1970_1990"] = dict(n=len(fuera), por_fuente=fuera.fecha_fuente.value_counts().to_dict(),
                                   ejemplos=fuera[["agencia", "archivo", "fecha_doc", "fecha_fuente"]].head(8).values.tolist())
chequear("C6 fechas dentro de 1970-1990", len(fuera) == 0, f"{len(fuera)} fuera de rango")
dm = set(zip(meta.agencia, meta.archivo))
dp = set(zip(pag.agencia, pag.archivo))
chequear("C7 sin páginas huérfanas (páginas sin documento)", dp <= dm, len(dp - dm))
chequear("C8 todo documento tiene páginas", dm <= dp, len(dm - dp))
chequear("C9 páginas (agencia, archivo, página) únicas", not pag.duplicated(["agencia", "archivo", "pagina"]).any(), "")
np_ = pag.groupby(["agencia", "archivo"]).size()
m2 = meta.set_index(["agencia", "archivo"])
dif = (np_.reindex(m2.index).fillna(0) != m2.paginas)
chequear("C10 páginas por documento = columna paginas", not dif.any(), int(dif.sum()))
rt = pag.groupby(["agencia", "archivo"]).retenida.sum().reindex(m2.index).fillna(0)
chequear("C11 retenidas por documento = columna paginas_retenidas", (rt == m2.paginas_retenidas).all(), int((rt != m2.paginas_retenidas).sum()))
chequear("C12 docs.json: mismas filas que documentos_meta.csv", len(D) == len(meta), f"{len(D)} vs {len(meta)}")
chequear("C13 docs.json: total de páginas igual", D.paginas.sum() == meta.paginas.sum(), f"{D.paginas.sum()} vs {meta.paginas.sum()}")
chequear("C14 docs.json: total de páginas retenidas igual", D.pret.fillna(0).sum() == meta.paginas_retenidas.sum(),
         f"{D.pret.fillna(0).sum()} vs {meta.paginas_retenidas.sum()}")
chequear("C15 indice.json: páginas legibles + baja = páginas totales", sum(a + b for a, b in indice.values()) == len(pag),
         f"{sum(a + b for a, b in indice.values())} vs {len(pag)}")
ids = set(D.id)
dmap = D.set_index("id").get("dup", pd.Series(dtype=object)).dropna()
chequear("C16 duplicados apuntan a un documento existente y no duplicado",
         dmap.isin(ids).all() and not dmap.isin(dmap.index).any(), "")
chequear("C17 el sitio no publica el tema de desclasificados.org.ar", "dorg_tema" not in D.columns, "")
chequear("C18 el sitio no publica asuntos tomados de desclasificados.org.ar",
         not any(d.get("fuente", {}).get("asunto") == DORG for d in docs), "")
chequear("C18b de desclasificados.org.ar solo se publican fecha, tipo y emisor (sin número de ficha)",
         all(k in ("fecha", "tipo", "emisor") for d in docs for k, v in d.get("fuente", {}).items() if v == DORG)
         and not any("dorg" in d for d in docs), "")
html = (RAIZ / "sitio" / "index.html").read_text(encoding="utf-8")
chequear("C19 index.html no usa dorg_tema", "dorg_tema" not in html, "")
chequear("C20 menciones: todo documento existe y no es duplicado", men.doc.isin(ids).all() and not men.doc.isin(dmap.index).any(),
         f"{(~men.doc.isin(ids)).sum()} inexistentes, {men.doc.isin(dmap.index).sum()} duplicados")
F = pd.DataFrame(rj["figuras"])
cmp_ = res.set_index("id")[["documentos", "paginas", "menciones"]].join(F.set_index("id")[["docs", "pags", "menc"]])
chequear("C21 retratos.json = resumen.csv (docs, páginas, menciones)",
         (cmp_.documentos == cmp_.docs).all() and (cmp_.paginas == cmp_.pags).all() and (cmp_.menciones == cmp_.menc).all(), "")
mc = men.groupby("figura").size().reindex(cmp_.index).fillna(0)
chequear("C22 menciones.csv.gz = conteo de menciones de resumen.csv", (mc == cmp_.menciones).all(), int((mc != cmp_.menciones).sum()))
md = men.groupby("figura").doc.nunique().reindex(cmp_.index).fillna(0)
chequear("C23 documentos distintos en menciones = resumen.csv", (md == cmp_.documentos).all(), int((md != cmp_.documentos).sum()))

# ------------------------------------------------------------------ B1. denominadores
U = D[D.get("dup").isna()] if "dup" in D else D
U = U.assign(pret=U.pret.fillna(0))
por_anio = U[U.anio.notna()].groupby("anio").agg(documentos=("id", "size"), paginas=("paginas", "sum"), retenidas=("pret", "sum"))
por_anio["pct_retenidas"] = (100 * por_anio.retenidas / por_anio.paginas).round(2)
por_anio["base_chica"] = por_anio.paginas < BASE_MIN
por_anio.index = por_anio.index.astype(int)
por_anio.to_csv(AQUI / "denominadores.csv", encoding="utf-8")
r74 = por_anio.loc[1974:1985]
R["denominadores"] = dict(anios_base_chica_1974_1985=r74.index[r74.base_chica].tolist(),
                          anios_base_chica_todos=por_anio.index[por_anio.base_chica].tolist(),
                          tabla_1974_1985=r74.reset_index().to_dict("records"))
pa = U.groupby("agencia").agg(documentos=("id", "size"), paginas=("paginas", "sum"), retenidas=("pret", "sum"))
pa["pct_retenidas"] = (100 * pa.retenidas / pa.paginas).round(2)
R["retenidas_por_agencia"] = pa.reset_index().to_dict("records")

# ------------------------------------------------------------------ B2. duplicados
con = D.assign(anio=D.anio)
a_con = con[con.anio.between(1974, 1985)].groupby("anio").size()
a_sin = U[U.anio.between(1974, 1985)].groupby("anio").size()
infl = ((a_con - a_sin) / a_sin * 100).round(1)
R["duplicados"] = dict(documentos=len(dups), paginas=int(dups.paginas.sum()), grupos=int(dups.grupo.nunique()),
                       entre_agencias=int((dups.agencia != dups.canon_agencia).sum()),
                       por_agencia=dups.agencia.value_counts().to_dict(),
                       inflacion_linea_tiempo_pct_por_anio=infl.to_dict(), max_inflacion_anio=float(infl.max()))
antes = AQUI / "resumen_antes.csv"
if antes.exists():
    ra = pd.read_csv(antes, encoding="utf-8-sig").set_index("id").documentos
    rn = res.set_index("id").documentos
    d_ = ((ra - rn) / rn.where(rn > 0) * 100).round(1).dropna().sort_values(ascending=False)
    R["duplicados"]["inflacion_retratos_pct_top"] = d_.head(8).to_dict()
    R["duplicados"]["inflacion_retratos_mediana_pct"] = float(d_.median())

# ------------------------------------------------------------------ B4. validación de tipo y emisor
GR = [("cable/mensaje", r"cable|telegram|teletype|message|airgram|airtel"), ("memorando", r"memo(?!.*buckslip)|conversation"),
      ("carta", r"letter"), ("prensa", r"newspaper|news article|clipping"),
      ("informe/paper", r"report|synopsis|summary|paper|talking points|sketch|study|assessment"),
      ]
def grupo_tipo(t):
    if not isinstance(t, str) or not t.strip() or t == "otro":
        return None
    for g, rx in GR:
        if re.search(rx, t, re.I):
            return g
    return "otro"

dorg = M.cargar_dorg()
mm = meta.copy()
mm["k"] = mm.archivo.map(lambda a: M.clave(a.replace("\\", "/").split("/")[-1]))
unico = ~mm.duplicated(["agencia", "k"], keep=False)
j = mm[unico].merge(dorg, on=["agencia", "k"])
# tipo: solo valores nuestros de texto o plantilla (no los completados desde desclasificados.org.ar)
t = j[j.tipo_fuente.isin(["texto", "plantilla"])].assign(g1=lambda x: x.tipo.map(grupo_tipo), g2=lambda x: x.tipo_d.map(grupo_tipo))
t = t[t.g1.notna() & t.g2.notna()]
t["ok"] = t.g1 == t.g2
# emisor: normalizado con las mismas reglas de fase2 y comparado con coincidencia aproximada (token_set_ratio >= 80)
def ne(s):
    s = M.norm_ent(s) if isinstance(s, str) else s
    return re.sub(r"[^a-z0-9 ]", " ", sin_tildes(s).lower()) if isinstance(s, str) else None
e = j[(j.emisor_fuente == "texto")].assign(e1=lambda x: x.emisor.map(ne), e2=lambda x: x.emisor_d.map(ne))
e = e[e.e1.notna() & e.e2.notna()]
e["sim"] = [fuzz.token_set_ratio(a, b) for a, b in zip(e.e1, e.e2)]
e["ok"] = e.sim >= 80
filas = []
for campo, df in (("tipo", t), ("emisor", e)):
    for ag, g in list(df.groupby("agencia")) + [("TOTAL", df)]:
        p, lo, hi = wilson(int(g.ok.sum()), len(g))
        filas.append(dict(campo=campo, agencia=ag, n=len(g), acuerdo=int(g.ok.sum()), pct=p, ic95_inf=lo, ic95_sup=hi))
vc = pd.DataFrame(filas)
vc.to_csv(AQUI / "validacion_campos.csv", index=False, encoding="utf-8")
R["validacion_campos"] = vc.to_dict("records")
R["validacion_tipo_confusion"] = pd.crosstab(t.g1, t.g2).to_dict()
R["validacion_emisor_desacuerdos"] = e[~e.ok][["agencia", "emisor", "emisor_d"]].head(12).values.tolist()

# ------------------------------------------------------------------ B5. muestra de alias
AMBIGUAS = ["anaya", "menendez_lb", "mario_menendez", "saint_jean", "alfredo_saint_jean", "castro_emb", "fidel_castro", "walsh", "viola"]
NOMBRES = set("""alberto alfredo ana andres antonio carlos cesar daniel diego eduardo enrique ernesto esteban federico fernando
francisco gabriel guillermo gustavo hector horacio hugo ignacio javier jorge jose juan julio leandro luis manuel marcelo
maria mario martin miguel norberto oscar pablo pedro rafael raul ricardo roberto rodolfo ruben santiago sergio tomas
victor john james robert william richard charles thomas george david paul mark donald frank peter edward hodding
amilcar asdrubal manuela silvio luciano benjamin iberico""".split())
TITULO = set("mr mrs ms dr gen general gral adm admiral almirante col colonel coronel brig lt capt amb ambassador embajador "
             "president presidente minister ministro bishop obispo cardinal cardenal msgr monsignor senator senador "
             "secretary secretario governor gobernador former ex".split())
OTRA = {  # marcas de otra persona en ±120 caracteres
    "castro_emb": r"\bfidel\b|\bcuba|\bruz\b|havana|habana",
    "saint_jean": r"\balfredo\b|interior\s+minister|ministro\s+del\s+interior|minister\s+of\s+(the\s+)?interior",
    "anaya": r"\bleandro\b",
    "fidel_castro": None,
}
AUTORIA = re.compile(r"(?:GDS|XDS|RDS|ADS|DECL|DECLAS|OADR|DRAFTED\s+BY|APPROVED\s+BY|CLEARED\s+BY)[^\n]{0,40}$", re.I)

def clasificar(fid, txt, a, b, anio):
    m = txt[a:b]
    ctx = txt[max(0, a - 120):b + 120]
    antes = txt[max(0, a - 45):a]
    if re.search(r"SINCERELY[^.\n]{0,60}$", txt[max(0, a - 70):a], re.I):
        return "falso positivo", "firma de carta, no una mención"
    if AUTORIA.search(antes):
        return "falso positivo", "marca de autoría (autoridad de clasificación o redacción), no una mención"
    if fid == "viola" and re.search(r"\b(?:se|que|no|lo|la|cual|quien|esto|esta|y)\s*$", txt[max(0, a - 12):a], re.I):
        return "falso positivo", "verbo 'viola' en castellano"
    if m.isupper() and re.match(r"\s*(?:\n|NNN|BT\b|CONFIDENTIAL|SECRET|UNCLASSIFIED|LIMITED)", txt[b:b + 25]) \
            and re.search(r"[.)]\s*$", txt[max(0, a - 6):a]):
        return "falso positivo", "firma de cable no detectada"
    rx = OTRA.get(fid)
    if rx and re.search(rx, ctx, re.I):
        return "otra persona", f"contexto: {re.search(rx, ctx, re.I).group(0)}"
    if fid == "fidel_castro":
        nxt = re.match(r"\s+([A-Z][a-zA-Z]+)", txt[b:b + 25])
        if nxt and nxt.group(1).lower() not in ("castro", "s"):
            return "otra persona", f"Fidel {nxt.group(1)}"
        if re.search(r"castro|cuba|havana|habana", ctx, re.I):
            return "correcta", "Castro o Cuba en el contexto"
        return "sin determinar", "Fidel sin apellido ni Cuba cerca"
    if fid == "mario_menendez" and not re.search(r"\bmario\b", m, re.I):
        if re.search(r"malvinas|falkland|stanley|governor|gobernador|islands", ctx, re.I):
            return "correcta", "Malvinas en el contexto"
        if re.search(r"c[oó]rdoba|third\s+corps|iii\s+corps|tercer\s+cuerpo|luciano", ctx, re.I) or (anio and anio < 1982):
            return "otra persona", "probablemente Luciano B. Menéndez (Córdoba / antes de 1982)"
        return "sin determinar", "General Menéndez sin contexto"
    if fid == "menendez_lb" and not re.search(r"luciano", m, re.I):
        if re.search(r"malvinas|falkland|stanley|governor|gobernador|islands", ctx, re.I):
            return "otra persona", "probablemente Mario B. Menéndez (Malvinas)"
    if fid == "saint_jean" and not re.search(r"ib[eé]rico", ctx, re.I):
        if re.search(r"governor|gobernador|province|provincia", ctx, re.I):
            return "correcta", "gobernador de Buenos Aires (Ibérico, 1976-81)"
        if anio and anio >= 1982:
            return "otra persona", "probablemente Alfredo Saint Jean (ministro del Interior, 1982-83)"
        return "sin determinar", "Saint Jean sin nombre de pila"
    prev = re.search(r"([A-Za-zÁÉÍÓÚáéíóú]+)\.?\s+$", txt[max(0, a - 25):a])
    if prev:
        w = sin_tildes(prev.group(1)).lower()
        propios = {sin_tildes(x).lower() for x in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñ]+", FIG[fid]["nombre"])}
        if w in NOMBRES and w not in propios and w not in TITULO:
            return "otra persona", f"nombre de pila distinto: {prev.group(1)}"
    return "correcta", "alias y contexto compatibles"

FIG = {r["id"]: r for r in csv.DictReader(open(RET / "figuras.csv", encoding="utf-8"))}
if "--sin-alias" not in sys.argv:
    textos = {}
    for f in sorted((DAT / "texto").glob("*.json.gz")):
        for doc, ps in json.loads(gzip.decompress(f.read_bytes())).items():
            for p, est, tx in ps:
                textos[(doc, p)] = tx
    top15 = res.sort_values("documentos", ascending=False).id.head(15).tolist()
    figs = top15 + [x for x in AMBIGUAS if x not in top15]
    rng = random.Random(SEMILLA)
    anio_doc = D.set_index("id").anio.to_dict()
    filas = []
    for fid in figs:
        mf = men[men.figura == fid].sort_values(["doc", "pagina", "ini"]).values.tolist()
        for _, doc, p, a, b, _t in rng.sample(mf, min(N_ALIAS, len(mf))):
            tx = textos[(doc, int(p))]
            cl, mot = clasificar(fid, tx, int(a), int(b), anio_doc.get(doc))
            filas.append(dict(figura=fid, nombre=FIG[fid]["nombre"], grupo="ambigua" if fid in AMBIGUAS else "top 15",
                              doc=doc, pagina=p, coincidencia=tx[int(a):int(b)],
                              contexto=re.sub(r"\s+", " ", tx[max(0, int(a) - 150):int(b) + 150]),
                              clasificacion=cl, motivo=mot, revision_max=""))
    with open(RET / "validacion_alias.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
va = pd.read_csv(RET / "validacion_alias.csv", encoding="utf-8-sig")
va["final"] = va.revision_max.fillna("").where(va.revision_max.fillna("") != "", va.clasificacion)
prec = []
for fid, g in va.groupby("figura", sort=False):
    c = g.final.value_counts()
    p, lo, hi = wilson(int(c.get("correcta", 0)), len(g))
    prec.append(dict(figura=fid, grupo=g.grupo.iloc[0], n=len(g), correcta=int(c.get("correcta", 0)),
                     otra_persona=int(c.get("otra persona", 0)), falso_positivo=int(c.get("falso positivo", 0)),
                     sin_determinar=int(c.get("sin determinar", 0)), precision=p, ic95=[lo, hi],
                     estado="revisada" if (g.revision_max.fillna("") != "").all() else "provisoria, sin revisión humana"))
R["alias"] = prec
tot = va.final.value_counts()
R["alias_total"] = dict(n=len(va), **tot.to_dict(), precision=wilson(int(tot.get("correcta", 0)), len(va)))

# ------------------------------------------------------------------ B6. léxico
mal_lex = lex[(lex.docs_figura < 3) | (lex.get("agencias_figura", pd.Series(2, index=lex.index)) < 2)]
chequear("B6 léxico: cada palabra en 3+ documentos y 2+ agencias", mal_lex.empty, len(mal_lex))
la = AQUI / "lexico_antes.csv"
if la.exists():
    old = pd.read_csv(la, encoding="utf-8-sig")
    o = set(zip(old[old.z_mayor_1_96].figura, old[old.z_mayor_1_96].palabra))
    n = set(zip(lex[lex.z_mayor_1_96].figura, lex[lex.z_mayor_1_96].palabra))
    R["lexico"] = dict(visibles_antes=len(o), visibles_ahora=len(n), salieron=len(o - n), entraron=len(n - o),
                       ejemplos_salieron=sorted(o - n)[:15])

# ------------------------------------------------------------------ B7. OCR por agencia
pg = pag.assign(leg=(pag.confianza >= CONF_MIN) & (pag.palabras_dic >= DIC_MIN) & (pag.retenida == 0))
oc = pg.groupby("agencia").agg(paginas=("leg", "size"), legibles=("leg", "sum"))
oc["pct_legible"] = (100 * oc.legibles / oc.paginas).round(1)
R["ocr_por_agencia"] = oc.sort_values("pct_legible").reset_index().to_dict("records")

# ------------------------------------------------------------------ B8. verbos y afirmaciones
visible = re.sub(r"<style.*?</style>", " ", html, flags=re.S)
PAT = r"aument\w*\s+(?:por|debido)|debido a|caus[aó]\w*|provoc\w*|gracias a|por culpa|demuestra|prueba que|revela\w*|reflej\w*|preocupaci[oó]n de ee|atenci[oó]n de ee|importancia|crucial|clave\b|obsesi\w*|alarmante|escandal\w*"
R["verbos"] = [dict(linea=html[:m.start()].count("\n") + 1, texto=visible[max(0, m.start() - 60):m.end() + 40].replace("\n", " "))
               for m in re.finditer(PAT, visible, re.I)]

# ------------------------------------------------------------------ B9. ética
R["figuras_por_perfil"] = Counter(f["perfil"] for f in FIG.values())
R["agregadas_por_frecuencia"] = [(f["id"], f["nombre"], f["perfil"], f["nota"]) for f in FIG.values() if f["origen"] == "agregada_por_frecuencia"]
R["etica_html"] = dict(victimas=len(re.findall(r"v[ií]ctima", html, re.I)), informantes=len(re.findall(r"informante", html, re.I)))

R["fallas"] = FALLAS
(AQUI / "resultados.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(f"chequeos: {len(R['chequeos'])}; fallan: {len(FALLAS)}")
for x in FALLAS:
    print("  FALLA", x)
print("duplicados:", {k: v for k, v in R["duplicados"].items() if k not in ("por_agencia", "inflacion_linea_tiempo_pct_por_anio")})
print("años base chica 1974-85:", R["denominadores"]["anios_base_chica_1974_1985"])
print(vc[vc.agencia == "TOTAL"].to_string(index=False))
print("alias:", R["alias_total"])
print(pd.DataFrame(prec)[["figura", "n", "correcta", "otra_persona", "falso_positivo", "sin_determinar", "precision"]].to_string(index=False))
print("léxico:", R.get("lexico", {}).get("salieron"), "salieron de", R.get("lexico", {}).get("visibles_antes"))
print("verbos:", len(R["verbos"]))
