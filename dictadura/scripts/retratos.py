"""Retratos por figura: menciones, reparto, co-menciones, citas y léxico distintivo.

Todo por reglas: alias (regex) de figuras.csv sobre el texto OCR de páginas legibles
(las mismas que busca el sitio: sitio/datos/texto/*.json.gz). No se codifica el tono:
el léxico es un recuento de sustantivos y adjetivos en ventanas de ±10 palabras,
comparado con log-odds con prior informativo (Monroe, Colaresi y Quinn 2008).

Entrada: figuras.csv, ../sitio/datos/docs.json.gz, ../sitio/datos/texto/*.json.gz
Salida:  resumen.csv, lexico.csv, menciones.csv.gz, ../sitio/datos/retratos.json
Uso:     python retratos.py
"""
import csv, gzip, json, math, random, re
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parent / "sitio" / "datos"
SEMILLA = 20261210
MIN_DOCS = 5          # tarjeta y léxico solo con 5 o más documentos
VENTANA = 10          # palabras a cada lado de la mención
CITA = 250            # caracteres por cita
TOP_LEX, MIN_LEX_DOCS, MIN_LEX_AGS = 15, 3, 2   # cada palabra: 3+ documentos y 2+ agencias (no una sola fuente)
PRIOR_FRAC = 0.10     # alfa0 del prior = 10% del recuento de fondo (con el 100% casi nada supera z 1,96)
Z_SIG = 1.96          # en el sitio se muestran solo las palabras con z >= 1,96
TERMINOS = ["montoneros", "erp", "condor", "videla", "massera", "viola", "galtieri", "desaparecidos",
            "malvinas", "mundial", "cidh", "timerman", "walsh", "santucho", "nuclear", "beagle"]
PROPIO = {"videla": "videla", "massera": "massera", "viola": "viola", "galtieri": "galtieri",
          "timerman": "timerman", "walsh": "walsh", "santucho": "santucho"}
grupo = lambda a: "DIA" if "DIA" in a else "OSD" if "OSD" in a else "Otras DoD" if a.startswith("DOD_") else a

# palabras que no aportan: nombres de pila, grados y ruido de encabezados de cable / OCR
EXTRA_STOP = set("""
mr mrs ms dr sr sra senor señor gen general gral adm admiral col colonel brig brigadier lt capt maj cmdr amb ambassador
minister ministro president presidente secretary secretario cardinal bishop msgr monsignor
page pages copy copies date subject ref reference para paragraph section tags cable msg message telegram
classified secret confidential unclassified noforn nofor wnintel limdis exdis nodis release review authority
state amembassy embassy buenos aires washington washdc secstate argentina argentine argentines
dept department doc docs info action origin approved drafted cleared
one two three four five six seven eight nine ten
entire text quote unquote end begin summary comment comments dist orig distribution addressee addressees
dent tion ment sion ing ted priority immediate routine
""".split())
ZIPF_MIN = 2.5  # palabra conocida en inglés o castellano (wordfreq); filtra basura de OCR


def cargar():
    docs = json.loads(gzip.decompress((DATOS / "docs.json.gz").read_bytes()))
    dups = {d["id"] for d in docs if d.get("dup")}   # duplicados (fase2/duplicados.py): no se cuentan
    pags = []
    for f in sorted((DATOS / "texto").glob("*.json.gz")):
        for doc, ps in json.loads(gzip.decompress(f.read_bytes())).items():
            if doc not in dups:
                pags += [(doc, p, t) for p, est, t in ps if est == 0 and t]
    return {d["id"]: d for d in docs if d["id"] not in dups}, pags


def leer_figuras():
    figs = list(csv.DictReader(open(AQUI / "figuras.csv", encoding="utf-8")))
    for f in figs:
        f["re"] = re.compile(f["alias"], re.I)
    return figs


def buscar_menciones(figs, pags):
    """Una sola pasada: alternancia con un grupo por figura. Devuelve todas las coincidencias (las firmas se filtran después)."""
    big = re.compile("|".join(f"(?P<g{i}>{f['alias']})" for i, f in enumerate(figs)), re.I)
    men = []  # (fig_id, doc, pag, ini, fin)
    for doc, p, t in pags:
        for m in big.finditer(t):
            men.append((figs[int(m.lastgroup[1:])]["id"], doc, p, m.start(), m.end()))
    return men


FIRMA_ANTES = re.compile(r"(?:[.)\]\"'”]|\d{6,7})\s*$")
FIRMA_DESPUES = re.compile(r"\s*(?:LIMITED OFFICIAL USE|CONFIDENTIAL|UNCLASSIFIED|SECRET|NNN|BT\b|&lt|<<|\n|\Z)|\s{2,}")
CIERRE = re.compile(r"SINCERELY(?:\s+YOURS)?\s*,?[^.\n]{0,60}$")
AUTORIDAD = re.compile(r"(?:GDS|XDS|RDS|ADS|DECL|DECLAS|OADR)[^()\n]{0,24}\(\s*$")


def es_firma(t, a, b):
    """Marcas de autoría, no menciones: (1) firma automática al pie de un cable ('... THIS. VANCE  CONFIDENTIAL'):
    nombre en mayúsculas tras fin de oración o encabezado de página y antes de una marca de clasificación o fin de línea;
    (2) autoridad de clasificación ('GDS 11/7/86 (SHLAUDEMAN, HARRY W.)')."""
    s = t[a:b]
    if not s.isupper():
        return False
    if AUTORIDAD.search(t[max(0, a - 40):a]):
        return True
    if CIERRE.search(t[max(0, a - 70):a]):   # firma de carta: "SINCERELY YOURS, RAUL H. CASTRO, AMBASSADOR"
        return True
    return bool(FIRMA_ANTES.search(t[max(0, a - 10):a])) and bool(FIRMA_DESPUES.match(t, b))


def cita(t, a, b):
    c = (a + b) // 2
    i, j = max(0, c - CITA // 2), min(len(t), c + CITA // 2)
    s = re.sub(r"\s+", " ", t[i:j]).strip()
    return ("…" if i else "") + s + ("…" if j < len(t) else "")


# ---------- citas: personas privadas ----------
# Decisión de Max (10/12/2026): se descarta la cita que nombra a alguien que no está en figuras.csv cerca de
# palabras de detención, desaparición, tortura o fuentes. Es una regla conservadora: descarta de más.
SENSIBLE = re.compile(r"\b(?:detain\w*|detention|disappear\w*|arrest\w*|kidnap\w*|abduct\w*|missing|prisoner\w*|"
                      r"tortur\w*|sources?|informants?|protect\w*|detenid\w*|desaparec\w*|secuestr\w*|pres[oa]s?|"
                      r"tortura\w*|fuentes?|informantes?)\b", re.I)
NOMBRES_PILA = set("""alberto alfredo alicia ana andres antonio beatriz carlos carmen cesar daniel diego eduardo elena enrique
ernesto esteban federico fernando francisco gabriel graciela guillermo gustavo hector horacio hugo ignacio javier jorge jose
juan julio laura leandro liliana luis manuel marcelo marta maria mario martin miguel monica norberto norma oscar pablo pedro
rafael raul ricardo roberto rodolfo ruben santiago sergio silvia susana tomas victor""".split())
NO_PERSONA = set("""argentina argentine argentines buenos aires cordoba rosario mendoza tucuman salta plata bahia blanca chile
uruguay brazil brasil paraguay bolivia peru washington america american americans embassy amembassy junta navy army air force
peronist peronists peronism montoneros erp conadep cidh oas un usg goa sec state department ministry minister government
january february march april may june july august september october november december monday tuesday wednesday thursday
friday saturday sunday mr mrs dr gen general col colonel ambassador president casa rosada federal police
catholic church christian human rights falklands malvinas beagle""".split())
_sin = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")


def nombra_privado(texto, propios):
    """True si la cita tiene una palabra sensible y algo que parece un nombre propio que no es de una figura."""
    if not SENSIBLE.search(texto):
        return False
    from wordfreq import zipf_frequency
    letras = [c for c in texto if c.isalpha()]
    mayus = bool(letras) and sum(c.isupper() for c in letras) / len(letras) > 0.6
    for m in re.finditer(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}", texto):
        w = m.group(); k = w.translate(_sin).lower()
        if k in NOMBRES_PILA:  # un nombre de pila solo es de una figura si lo sigue el apellido de una figura
            sig = re.match(r"[\s.]+(?:[A-Za-z]\.\s*)?([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,})", texto[m.end():])
            if sig and f"{k}|{sig.group(1).translate(_sin).lower()}" in propios:
                continue
            return True
        if k in propios or k in NO_PERSONA or k in EXTRA_STOP:
            continue
        if mayus:
            if k in NOMBRES_PILA or (k.endswith("ez") and len(k) >= 5) or zipf_frequency(k, "en") < 2.5:
                return True
        elif w[0].isupper():
            inicio = bool(re.search(r"[.!?]\s*$|^\W*$", texto[max(0, m.start() - 3):m.start()]))
            # a principio de oración solo cuenta si no es una palabra común
            if k in NOMBRES_PILA or zipf_frequency(k, "en") < (3.0 if inicio else 4.5):
                return True
    return False


def elegir_citas(ms, BY, textos, rng, propios=frozenset(), descartes=None):
    """5 citas al azar (semilla fija), una por agencia mientras haya agencias distintas; después, documentos distintos.
    Se saltean las citas que pueden nombrar a personas privadas (nombra_privado)."""
    ms = sorted(ms)
    rng.shuffle(ms)
    out, ags, dds, malas = [], set(), set(), set()
    for ronda in (0, 1):
        for m in ms:
            if len(out) == 5:
                break
            ag = BY[m[1]]["agencia"]
            if (ronda == 0 and ag in ags) or m[1] in dds or m in malas:
                continue
            if nombra_privado(cita(textos[(m[1], m[2])], m[3], m[4]), propios):
                malas.add(m)
                continue
            out.append(m); ags.add(ag); dds.add(m[1])
    if descartes is not None:
        descartes[ms[0][0] if ms else ""] = len(malas)
    return [dict(doc=m[1], pag=m[2], agencia=BY[m[1]]["agencia"], fecha=BY[m[1]].get("fecha"),
                 texto=cita(textos[(m[1], m[2])], m[3], m[4])) for m in out]


# ---------- léxico ----------
def ventanas_lexico(figs, men, textos, spans_pag):
    """Para cada mención, sustantivos y adjetivos (lema) en ±10 palabras; recuento binario por documento."""
    import spacy
    from spacy.lang.en.stop_words import STOP_WORDS
    from spacy.lang.es.stop_words import STOP_WORDS as ES
    from wordfreq import zipf_frequency
    nlp = spacy.load("en_core_web_sm", disable=["parser", "ner"])
    conocida = {}
    nombres = set()
    for f in figs:
        nombres |= {w.lower() for w in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]+", f["nombre"])}
    nombres |= {"jorge", "rafael", "emilio", "eduardo", "roberto", "carlos", "jose", "juan", "maria", "isabel", "videla",
                "peron", "hoz", "martinez", "lopez", "perez", "suarez", "diaz", "estela"}
    stop = set(STOP_WORDS) | set(ES) | EXTRA_STOP | nombres
    # nombres propios que el etiquetador toma por sustantivos en los cables en mayúsculas: en las páginas en
    # minúscula del corpus aparecen con mayúscula inicial casi siempre (>90%) y no son palabras muy comunes
    may, minus = Counter(), Counter()
    for t in textos.values():
        letras = re.sub(r"[^A-Za-z]", "", t[:2000])
        if not letras or sum(c.isupper() for c in letras) / len(letras) > 0.5:
            continue
        for w in re.findall(r"(?<![.!?]\s)\b[A-Za-z]{3,}\b", t):
            (may if w[0].isupper() else minus)[w.lower()] += 1
    propios = {w for w, n in may.items() if n >= 3 and n / (n + minus[w]) > 0.9 and zipf_frequency(w, "en") < 3.5}
    stop |= propios
    pal = re.compile(r"\S+")
    items, meta = [], []
    for fid, doc, p, a, b in men:
        t = textos[(doc, p)]
        ws = list(pal.finditer(t))
        k = next((i for i, w in enumerate(ws) if w.end() > a), None)
        if k is None:
            continue
        k2 = next((i for i in range(k, len(ws)) if ws[i].end() >= b), k)
        lo, hi = max(0, k - VENTANA), min(len(ws), k2 + 1 + VENTANA)
        x0, x1 = ws[lo].start(), ws[hi - 1].end()
        # une palabras cortadas por guion de fin de línea ("PRESI- DENT") sin mover las posiciones del resto
        frag = re.sub(r"(\w)-(\s+)(\w+)", lambda m: m.group(1) + m.group(3) + " " * (1 + len(m.group(2))), t[x0:x1])
        # los códigos de la línea TAGS (PREL, PINS, SHUM...) no son palabras del texto: se borran (mismo largo)
        frag = re.sub(r"TAGS?\s*:[^\n]*", lambda m: " " * len(m.group()), frag)
        letras = [c for c in frag if c.isalpha()]
        if letras and sum(c.isupper() for c in letras) / len(letras) > 0.6:
            frag = frag.lower()  # cables en mayúsculas: el etiquetador funciona mejor en minúscula
        # posiciones de cualquier mención (de cualquier figura) dentro de la ventana, para excluirlas
        excl = [(s - x0, e - x0) for s, e in spans_pag[(doc, p)] if e > x0 and s < x1]
        items.append(frag)
        meta.append((fid, doc, p, excl, re.sub(r"\s+", " ", t[x0:x1]).strip()))
    por_fig = defaultdict(lambda: defaultdict(set))  # fig -> lema -> {docs}
    ejemplos = defaultdict(list)                       # (fig, lema) -> [(doc, pag, ventana)]
    for d, (fid, doc, p, excl, crudo) in zip(nlp.pipe(items, batch_size=256), meta):
        vistos = set()
        for tok in d:
            if tok.pos_ not in ("NOUN", "ADJ") or not tok.is_alpha or len(tok) < 3:
                continue
            if any(s <= tok.idx < e for s, e in excl):
                continue
            lem = tok.lemma_.lower()
            if lem in stop or tok.lower_ in stop or len(lem) < 3:
                continue
            if lem not in conocida:
                conocida[lem] = max(zipf_frequency(lem, "en"), zipf_frequency(lem, "es")) >= ZIPF_MIN
            if not conocida[lem]:
                continue
            por_fig[fid][lem].add(doc)
            if lem not in vistos:
                ejemplos[(fid, lem)].append((doc, p, crudo)); vistos.add(lem)
    return por_fig, ejemplos


def log_odds(yi, yj, prior):
    """Monroe et al. (2008), ec. 22: log-odds con prior de Dirichlet informativo; devuelve z por palabra."""
    ni, nj, a0 = sum(yi.values()), sum(yj.values()), sum(prior.values())
    z = {}
    for w, aw in prior.items():
        ci, cj = yi.get(w, 0), yj.get(w, 0)
        if ci == 0:
            continue
        d = math.log((ci + aw) / (ni + a0 - ci - aw)) - math.log((cj + aw) / (nj + a0 - cj - aw))
        z[w] = d / math.sqrt(1 / (ci + aw) + 1 / (cj + aw))
    return z


def agregar_validacion(S):
    """Precisión de los alias en la muestra de auditoria/auditar.py (retratos/validacion_alias.csv).
    Si Max completó revision_max, vale esa clasificación; si no, la de las reglas (provisoria)."""
    fv = AQUI / "validacion_alias.csv"
    if fv.exists():
        val = defaultdict(Counter)
        for r in csv.DictReader(open(fv, encoding="utf-8-sig")):
            val[r["figura"]][(r.get("revision_max") or r["clasificacion"]).strip()] += 1
        for fid, c in val.items():
            if fid in S:
                n = sum(c.values())
                S[fid]["val"] = dict(n=n, ok=c["correcta"], otra=c["otra persona"], fp=c["falso positivo"],
                                     humana=any(1 for r in csv.DictReader(open(fv, encoding="utf-8-sig"))
                                                if r["figura"] == fid and (r.get("revision_max") or "").strip()))
    

def solo_validacion():
    """python retratos.py --solo-val: agrega la precisión de los alias a retratos.json sin rehacer el resto."""
    j = json.loads((DATOS / "retratos.json").read_text(encoding="utf-8"))
    agregar_validacion({f["id"]: f for f in j["figuras"]})
    (DATOS / "retratos.json").write_text(json.dumps(j, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("validación de alias agregada a retratos.json")


def main():
    rng = random.Random(SEMILLA)
    BY, pags = cargar()
    figs = leer_figuras()
    F = {f["id"]: f for f in figs}
    textos = {(d, p): t for d, p, t in pags}
    # caché de la pasada de regex (lenta): se rehace si cambia figuras.csv
    import hashlib, pickle
    huella = hashlib.md5((AQUI / "figuras.csv").read_bytes() + str(len(pags)).encode()).hexdigest()
    cache = AQUI / "_cache_menciones.pkl"
    if cache.exists() and pickle.loads(cache.read_bytes())[0] == huella:
        crudas = pickle.loads(cache.read_bytes())[1]
    else:
        crudas = buscar_menciones(figs, pags)
        cache.write_bytes(pickle.dumps((huella, crudas)))
    men, firmas = [], Counter()
    for m in crudas:
        if es_firma(textos[(m[1], m[2])], m[3], m[4]):
            firmas[m[0]] += 1
        else:
            men.append(m)
    spans_pag = defaultdict(list)
    for fid, d, p, a, b in men:
        spans_pag[(d, p)].append((a, b))
    with gzip.open(AQUI / "menciones.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh); w.writerow(["figura", "doc", "pagina", "ini", "fin", "texto"])
        for fid, d, p, a, b in men:
            w.writerow([fid, d, p, a, b, textos[(d, p)][a:b]])

    docs_f = defaultdict(set); pags_f = defaultdict(set); men_f = defaultdict(list)
    for m in men:
        docs_f[m[0]].add(m[1]); pags_f[m[0]].add((m[1], m[2])); men_f[m[0]].append(m)

    resumen, salida = [], []
    PROPIOS = {w.translate(_sin).lower() for f in figs for w in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}", f["nombre"])}
    for f in figs:  # pares nombre de pila + apellido de cada figura ("juan|peron")
        ws = [w.translate(_sin).lower() for w in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}", f["nombre"])]
        PROPIOS |= {f"{a}|{b}" for i, a in enumerate(ws) for b in ws[i + 1:]}
    DESCARTES = {}
    for f in figs:
        fid, ds = f["id"], docs_f[f["id"]]
        ags = Counter(BY[d]["agencia"] for d in ds)
        grs = Counter(grupo(BY[d]["agencia"]) for d in ds)
        anios = Counter(BY[d].get("anio") or "sin fecha" for d in ds)
        fechas = sorted(BY[d]["fecha"] for d in ds if BY[d].get("fecha"))
        temas = Counter(t for d in ds for t in BY[d].get("terminos", []) if t != PROPIO.get(fid))
        co = Counter()
        for g in figs:
            if g["id"] != fid:
                n = len(ds & docs_f[g["id"]])
                if n:
                    co[g["id"]] = n
        citas = elegir_citas(men_f[fid], BY, textos, rng, PROPIOS, DESCARTES) if ds else []
        r = dict(id=fid, nombre=f["nombre"], perfil=f["perfil"], origen=f["origen"], documentos=len(ds),
                 paginas=len(pags_f[fid]), menciones=len(men_f[fid]), firmas_excluidas=firmas[fid],
                 primera_fecha=fechas[0] if fechas else "", ultima_fecha=fechas[-1] if fechas else "",
                 por_agencia="; ".join(f"{k}:{v}" for k, v in ags.most_common()),
                 por_anio="; ".join(f"{k}:{v}" for k, v in sorted(anios.items(), key=lambda x: str(x[0]))),
                 temas="; ".join(f"{k}:{v}" for k, v in temas.most_common(5)),
                 co_menciones="; ".join(f"{F[k]['nombre']}:{v}" for k, v in co.most_common(3)))
        for i, c in enumerate(citas, 1):
            r[f"cita{i}"] = f"[{c['doc']} p.{c['pag']}] {c['texto']}"
        resumen.append(r)
        salida.append(dict(id=fid, nombre=f["nombre"], perfil=f["perfil"], origen=f["origen"], nota=f.get("nota") or "",
                           busqueda=f.get("busqueda") or "", firmas=firmas[fid], docs=len(ds), pags=len(pags_f[fid]), menc=len(men_f[fid]),
                           desde=r["primera_fecha"], hasta=r["ultima_fecha"],
                           anios={str(k): v for k, v in anios.items()}, grupos=dict(grs.most_common()),
                           agencias=dict(ags.most_common()), temas=temas.most_common(5),
                           co=[[k, v] for k, v in co.most_common(3)], citas=citas, lex=[]))

    # léxico
    con_lex = [f for f in figs if len(docs_f[f["id"]]) >= MIN_DOCS]
    por_fig, ejemplos = ventanas_lexico(figs, [m for m in men if len(docs_f[m[0]]) >= MIN_DOCS], textos, spans_pag)
    cnt = {fid: Counter({w: len(v) for w, v in d.items()}) for fid, d in por_fig.items()}
    n_ags = {fid: {w: len({BY[x]["agencia"] for x in v}) for w, v in d.items()} for fid, d in por_fig.items()}
    pickle.dump((cnt, {f["id"]: f["perfil"] for f in con_lex}), open(AQUI / "_tmp" / "conteos_lex.pkl", "wb"))
    fondo = Counter()
    for c in cnt.values():
        fondo.update(c)
    # prior informativo: frecuencias de todas las ventanas (todas las figuras), escaladas a alfa0 = 10% del total
    prior = {w: v * PRIOR_FRAC for w, v in fondo.items()}
    S = {s["id"]: s for s in salida}
    filas_lex = []
    for f in con_lex:
        fid = f["id"]
        pares = [g["id"] for g in con_lex if g["perfil"] == f["perfil"] and g["id"] != fid]
        contraste = "resto del perfil" if pares else "resto de las figuras"
        if not pares:
            pares = [g["id"] for g in con_lex if g["id"] != fid]
        yj = Counter()
        for g in pares:
            yj.update(cnt.get(g, {}))
        yi = cnt.get(fid, Counter())
        z = log_odds(yi, yj, prior)
        na = n_ags.get(fid, {})
        top = [(w, v) for w, v in sorted(z.items(), key=lambda x: -x[1])
               if yi[w] >= MIN_LEX_DOCS and na.get(w, 0) >= MIN_LEX_AGS and v > 0][:TOP_LEX]
        lex = []
        for w, v in top:
            ex = sorted(ejemplos[(fid, w)])
            doc, p, txt = random.Random(f"{SEMILLA}-{fid}-{w}").choice(ex)
            lex.append(dict(w=w, z=round(v, 2), n=yi[w], ags=na[w], doc=doc, pag=p, ej=txt, sig=v >= Z_SIG))
            filas_lex.append(dict(figura=fid, nombre=f["nombre"], perfil=f["perfil"], contraste=contraste, palabra=w,
                                  z=round(v, 2), z_mayor_1_96=v >= Z_SIG, docs_figura=yi[w], agencias_figura=na[w], docs_contraste=yj.get(w, 0),
                                  ejemplo_doc=doc, ejemplo_pag=p, ejemplo=txt, tipo="descriptivo"))
        S[fid]["lex"] = lex
        S[fid]["contraste"] = contraste

    cols = list(resumen[0].keys()) + [f"cita{i}" for i in range(1, 6) if f"cita{i}" not in resumen[0]]
    with open(AQUI / "resumen.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(resumen)
    with open(AQUI / "lexico.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas_lex[0].keys())); w.writeheader(); w.writerows(filas_lex)
    agregar_validacion(S)
    meta = dict(semilla=SEMILLA, min_docs=MIN_DOCS, ventana=VENTANA, total_docs=len(BY),
                nombres={f["id"]: f["nombre"] for f in figs})
    (DATOS / "retratos.json").write_text(json.dumps(dict(meta=meta, figuras=salida), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n5 = sum(1 for s in salida if s["docs"] >= MIN_DOCS)
    print(f"{len(figs)} figuras; {n5} con {MIN_DOCS}+ documentos; {len(men)} menciones")
    meta["citas_descartadas"] = sum(DESCARTES.values())
    (DATOS / "retratos.json").write_text(json.dumps(dict(meta=meta, figuras=salida), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    pocas = [s["nombre"] for s in salida if s["docs"] >= MIN_DOCS and len(s["citas"]) < 5]
    print(f"citas descartadas por posible persona privada: {meta['citas_descartadas']}; figuras con menos de 5 citas: {pocas}")
    for s in sorted(salida, key=lambda s: -s["docs"])[:12]:
        print(f"  {s['nombre']:45} {s['docs']:5} docs  {s['pags']:5} p.  lex: {', '.join(x['w'] for x in s['lex'][:8])}")


if __name__ == "__main__":
    import sys
    solo_validacion() if "--solo-val" in sys.argv else main()
