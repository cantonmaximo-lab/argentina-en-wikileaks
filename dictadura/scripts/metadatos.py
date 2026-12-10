"""Fase 2: metadatos por documento con reglas (sin LLM).
Entrada: paginas.csv.gz, documentos.csv, desclasificados_org.csv (CSV de desclasificados.org.ar, indexado a mano).
Salida: documentos_meta.csv, cobertura.md, validacion_muestra.csv, validacion_desclasificados_org.md.
Uso: python metadatos.py
"""
import os, re
import pandas as pd
from rapidfuzz.distance import Levenshtein

AQUI = os.path.dirname(os.path.abspath(__file__))
CONF_MIN, DIC_MIN = 45, 0.35   # umbrales finales del OCR (DECISIONES.md): debajo de cualquiera = calidad baja
AMIN, AMAX = 1970, 1990

MESES = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10,
         "NOV": 11, "DEC": 12, "ENE": 1, "ABR": 4, "AGO": 8, "SET": 9, "DIC": 12}
MES_LARGO = {"JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4, "MAY": 5, "JUNE": 6, "JULY": 7, "AUGUST": 8,
             "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12, "ENERO": 1, "FEBRERO": 2, "MARZO": 3,
             "ABRIL": 4, "MAYO": 5, "JUNIO": 6, "JULIO": 7, "AGOSTO": 8, "SEPTIEMBRE": 9, "SETIEMBRE": 9,
             "OCTUBRE": 10, "NOVIEMBRE": 11, "DICIEMBRE": 12}
ML = "|".join(sorted(MES_LARGO, key=len, reverse=True))
MC = "JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEPT?|OCT|NOV|DEC"
D = r"[0-9@OIlSBG]"   # dígito con confusiones típicas del OCR
OCRMAP = str.maketrans({"@": "0", "O": "0", "I": "1", "l": "1", "S": "5", "B": "8", "G": "6"})

def dig(s):
    return int(s.translate(OCRMAP))

def anio(y):
    y = dig(y)
    if y < 100:
        y += 1900
    return y if AMIN <= y <= AMAX else None

def mk(y, m=None, d=None):
    if y is None:
        return None
    if m and 1 <= m <= 12:
        if d and 1 <= d <= 31:
            return f"{y:04d}-{m:02d}-{d:02d}"
        return f"{y:04d}-{m:02d}"
    return f"{y:04d}"

# Formatos de fecha genéricos -> función que devuelve AAAA-MM-DD
P_FECHAS = [
    (re.compile(rf"\b({ML})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.I),
     lambda m: mk(anio(m[3]), MES_LARGO[m[1].upper()], int(m[2]))),
    (re.compile(rf"\b(\d{{1,2}})\s+(?:de\s+)?({ML})\.?,?\s+(?:de\s+)?(\d{{4}})\b", re.I),
     lambda m: mk(anio(m[3]), MES_LARGO[m[2].upper()], int(m[1]))),
    (re.compile(rf"\b(\d{{1,2}})\s*({MC})\.?\s*(\d{{2}}|\d{{4}})\b", re.I),
     lambda m: mk(anio(m[3]), MESES[m[2].upper()[:3]], int(m[1]))),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})\b"),
     lambda m: mk(anio(m[3]), int(m[1]), int(m[2]))),
    (re.compile(rf"\b({ML})\s*,?\s+(\d{{4}})\b", re.I),
     lambda m: mk(anio(m[2]), MES_LARGO[m[1].upper()])),
]

def primera_fecha(s):
    """Primera fecha válida (año 1970-1990) por posición en s."""
    mejores = []
    for rx, f in P_FECHAS:
        for m in rx.finditer(s):
            try:
                v = f(m)
            except (ValueError, KeyError):
                v = None
            if v:
                mejores.append((m.start(), v))
                break
    return min(mejores)[1] if mejores else None

R_ETQ = re.compile(r"\b(DATE\s+OF\s+(?:INFO(?:RMATION)?|REPORT)|DATE)\s*[:.;|]?\s*(.{0,60})", re.I)
R_DTG = re.compile(rf"(?<![0-9A-Z])(?:[ROPZ]\s+)?({D}{{2}})({D}{{2}})({D}{{2}})?\s*[Z2]\s*({MC})\s*({D}{{2}})\b")
R_DATED = re.compile(r"\bdated\s+(.{0,40})", re.I)
R_NOMBRE = [
    # DTG en el nombre (DIA): 112027ZMAR83
    (re.compile(rf"(?<!\d)(\d{{2}})\d{{4}}Z({MC})(\d{{2}})(?!\d)", re.I),
     lambda m: mk(anio(m[3]), MESES[m[2].upper()[:3]], int(m[1]))),
    # Navy y otros: 05.27.1980, 5.15.1980, 6-13-1975 (mes primero)
    (re.compile(r"(?<![\d.-])(\d{1,2})[.-](\d{1,2})[.-](19[789]\d)(?!\d)"), lambda m: mk(anio(m[3]), int(m[1]), int(m[2]))),
    # 27Mar76, 11 august 1978, 5 aug 75
    (re.compile(rf"(?<![\d-])(\d{{1,2}})\s*({MC})[a-z]*\.?,?\s*(19[789]\d|[789]\d)(?![\d-])", re.I),
     lambda m: mk(anio(m[3]), MESES[m[2].upper()[:3]], int(m[1]))),
    (re.compile(r"(19[789]\d)[-_]?([01]\d)[-_]?([0-3]\d)"), lambda m: mk(anio(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"(?<!\d)(19[789]\d)(?!\d)"), lambda m: mk(anio(m[1]))),
]

def fecha_doc(texto, archivo):
    for m in R_ETQ.finditer(texto):
        v = primera_fecha(m[2])
        if v:
            return v, "etiqueta DATE"
    for m in R_DTG.finditer(texto):
        try:
            y = anio(m[5]); dd = dig(m[1])
        except ValueError:
            continue
        v = mk(y, MESES[m[4].upper()[:3]], dd)
        if v:
            return v, "DTG cable"
    for m in R_DATED.finditer(texto):
        v = primera_fecha(m[1])
        if v:
            return v, "dated"
    v = primera_fecha(texto)
    if v:
        return v, "primera fecha"
    nombre = re.sub(r"\[\d+\]", "", os.path.basename(archivo.replace("\\", "/")))   # [15515195] de la CIA no es fecha
    nombre = re.sub(r"^\d{4}-ARG-\d+", "", nombre)                                    # 2017-ARG-0382 de Navy tampoco
    for rx, f in R_NOMBRE:
        m = rx.search(nombre)
        if m and f(m):
            return f(m), "nombre_archivo"
    return None, None


# ---- título (CIA y DoD): nombre del archivo limpio
R_GENERICO = re.compile(r"^(?:document\s*[\d-]+|dia[si]?din\b.*|dindum\b.*|thumbs|\d{6}\s*z\s*[a-z]{3}\s*\d{2}|i\.?r\.?[\s\d-]*|[\d\s._-]*)$", re.I)

def es_cia_dod(ag):
    return ag == "CIA" or ag.startswith("DOD_")

def titulo(archivo):
    t = os.path.basename(archivo.replace("\\", "/"))
    t = re.sub(r"\.pdf$", "", t, flags=re.I)
    t = re.sub(r"\[\d+\]", "", t)
    t = re.sub(r"_\d+$", "", t.strip())
    t = re.sub(r"^\d{4}-ARG-\d+\s*", "", t)
    t = re.sub(r"^\((?:EST(?:IMATED)?\.?\s*PUB(?:LICATION)?\.?\s*DATE)\)\s*", "", t, flags=re.I)
    t = re.sub(rf"[,\s]+(?:\d{{1,2}}[.-]\d{{1,2}}[.-](?:19)?\d{{2}}|\d{{1,2}}\s*(?:{MC})[a-z]*\.?,?\s*(?:19)?\d{{2}})$", "", t, flags=re.I)
    t = t.replace("_ ", ": ").replace("_", " ")
    t = re.sub(r"\s+", " ", t).strip(" ,.-")
    if len(t) < 4 or R_GENERICO.match(t):
        return None
    return t

# ---- tipo
TIPOS = [
    ("newspaper clipping", re.compile(r"FD-350|Mount Clipping", re.I)),
    ("FBI airtel/teletype", re.compile(r"\bAIRTEL\b|\bTELETYPE\b|\bFD-\d{2,4}\b", re.I)),
    ("intelligence report", re.compile(r"INTELLIGENCE\s+INFORMATION\s+REPORT|\bIIR\b|INFORMATION\s+REPORT"
                                      r"|Weekly\s+Situation\s+Report|National\s+Intelligence\s+(?:Daily|Estimate|Bulletin)"
                                      r"|INTELLIGENCE\s+(?:NOTICE|SUMMARY|APPRAISAL|ASSESSMENT|MEMORANDUM)|\bDIA[SI]?DIN\b", re.I)),
    ("airgram", re.compile(r"\bAIRGRAM\b", re.I)),
    ("memorandum", re.compile(r"\bMEMORANDUM\b|\bMEMO\s+FOR\b", re.I)),
    ("telegram/cable", re.compile(rf"\bTELEGRAM\b|DEPARTMENT\s+OF\s+STATE\s+TELE|^\s*FM\s+\S|^\s*ACTION:?\s+SECSTATE|{R_DTG.pattern}", re.M)),
    ("letter", re.compile(r"^\s*Dear\s+\w|\bSincerely\b|Querido|Estimado", re.M)),
]

def tipo_doc(cab, texto12, lang):
    hits = [(m.start(), t) for t, rx in TIPOS if (m := rx.search(cab))]
    if hits:
        return min(hits)[1]
    if re.search(r"\bSincerely\b|^\s*Dear\s", texto12, re.M):
        return "letter"
    # castellano + inglés sugiere recorte de prensa, salvo que haya marcas de cable o de documento oficial
    # (auditoría 10/12: 129 cables cruzados con desclasificados.org.ar habían quedado como recortes)
    if lang == "eng+spa" and not re.search(r"AMEMBASSY|SECSTATE|AMCONSUL|\bE\.?\s?O\.?\s?1\d{4}|\bTAGS\b|\bSUBJECT\b|PAGE\s*0\d|\bINFO\b", texto12, re.I):
        return "newspaper clipping"
    return "otro"

# ---- clasificación
NIVELES = ["UNCLASSIFIED", "LIMITED OFFICIAL USE", "CONFIDENTIAL", "SECRET", "TOP SECRET"]
R_IGNORAR = re.compile(r"DECLASSIFIED|UNCLASSIFIED\s+BY|UNCLASSIFIED\s+U\.?\s*S\.?\s+Department|HEREIN\s+(?:IS|ARE)\s+UNCLASSIFIED"
                       r"|SECRET\s+SERVICE|DOWNGRADED\s+TO\s+\w+|Classified\s+by|CLASSIFIED\s+BY", re.I)
R_NIV = [
    ("TOP SECRET", re.compile(r"\bTOP[\s-]*SECRET\b|\bTop[\s-]*Secret\b")),
    ("SECRET", re.compile(r"(?<![A-Za-z])(SECRET|Secret|S\s?E\s?C\s?R\s?E\s?T|SECRE[T7]_?|Se[ce]fet)(?![A-Za-z])")),
    # CONFIDENTIAL con OCR ruidoso: "CONAIBENMFAL", "CONFIBENTIAL", "C O N F I D E N T I A L"
    ("CONFIDENTIAL", re.compile(r"\bC[O0Q]N[FA][A-Z1|]{4,8}AL\b|\bC\s?O\s?N\s?F\s?I\s?D\s?E\s?N\s?T\s?I\s?A\s?L\b"
                                r"|\bConfidential\b|^\s*CONFI?D?\w*\s+(?:BUENOS|STATE|SECTION)", re.M)),
    ("LIMITED OFFICIAL USE", re.compile(r"LIMITED\s+OFFICIAL\s+USE|\bLOU\b")),
    ("UNCLASSIFIED", re.compile(r"\bUNCLASSIFIED\b|\bUnclassified\b")),
]

def clasificacion(t):
    t = R_IGNORAR.sub(" ", t)
    for n, rx in R_NIV:
        for m in rx.finditer(t):
            if n != "UNCLASSIFIED" and m[0][0].isupper() and not m[0].isupper():
                ini = t.rfind("\n", 0, m.start()) + 1; fin = t.find("\n", m.end())
                if len(t[ini:fin if fin > 0 else None].strip()) > 25:   # "Secret" en prosa: no cuenta
                    continue
            return n
    return None

# Aproximada (CIA y DoD, cuando la exacta no encontró nada): distancia de edición ≤2 contra cada nivel,
# solo en las primeras 15 líneas de la página 1 y solo en palabras en mayúsculas (marcas de encabezado).
NIV_FUZZY = ["TOP SECRET", "LIMITED OFFICIAL USE", "UNCLASSIFIED", "CONFIDENTIAL", "SECRET"]
FALSOS = {"CLASSIFIED", "DECLASSIFIED", "SECRETS", "SECRETARY", "SECRETARIAT", "SECRETARIA", "SECRETO", "SECTOR",
          "SECRETLY", "CONFIDENCE", "CONFIDENT"}

R_SELLO = re.compile(r"DETERMIN|IN\s+FULL|RELEAS|AUTHORITY|REVIEW|\bE\.?\s?O\.?\s?\d", re.I)

def clasificacion_fuzzy(p1):
    for linea in R_IGNORAR.sub(" ", p1).split("\n")[:15]:
        if R_SELLO.search(linea):   # sellos de desclasificación ("DECLASSIFIED IN FULL", "DETERMINED TO BE ...")
            continue
        pal = [w.upper() for w in re.findall(r"[A-Za-z0-9|!$]{2,}", linea)
               if sum(c.isupper() or not c.isalpha() for c in w) >= 0.75 * len(w)]   # "C0NFIDENTlAL" sí, prosa no
        for niv in NIV_FUZZY:
            k = niv.count(" ") + 1
            for i in range(len(pal) - k + 1):
                v = " ".join(pal[i:i + k])
                if pal[i] in FALSOS or abs(len(v) - len(niv)) > 2:
                    continue
                tope = 1 if niv == "SECRET" else 2   # SECRET con 2 cambios confunde SECDEF/SECT (visto en DoD)
                if Levenshtein.distance(v, niv, score_cutoff=tope) <= tope:
                    return niv
    return None

# ---- tipo por plantilla de la agencia (cuando las reglas dejaron "otro")
R_DIA_IR = re.compile(r"\bI\.?R\.?\b|INTELLIGENCE\s+INFORMATION\s+REPORT|\bDIA[SI]?DIN\b", re.I)
R_MSG = re.compile(rf"^\s*(?:FM|FROM|TO|INFO|SUBJ|MSGID|BT|NNNN)\b|\bZNY\b|\bR[TU]{{2}}[A-Z]{{3,}}|{R_DTG.pattern}", re.M)

def tipo_plantilla(ag, archivo, p1):
    cab = "\n".join(p1.split("\n")[:15])
    nombre = os.path.basename(archivo.replace("\\", "/"))
    if ag.startswith("DOD_DIA") and (R_DIA_IR.search(cab) or R_DIA_IR.search(nombre)):
        return "intelligence report"
    if ag == "DOD_NAVY" and re.search(r"\d{4}-ARG", nombre) and len(R_MSG.findall(cab)) >= 2:
        return "message"
    return None

# ---- asunto, emisor, destinatario
R_SUBJ = re.compile(r"^[^\w\n]{0,3}(?:SUBJECT|Subject|SUBJ|Subj|RE|Re)\s*[:;|.]\s*(.*)$", re.M)

def asunto(t):
    for m in R_SUBJ.finditer(t):
        s = m[1].strip(" |:_-")
        if len(s) < 4:   # el texto quedó en la línea siguiente
            sig = t[m.end():].lstrip("\n").split("\n", 1)[0].strip(" |:_-")
            s = sig if len(sig) >= 4 else ""
        if s:
            return re.sub(r"\s+", " ", s)[:200]
    return None

BA = r"[BS8]\s*U\s*E\s*N\s*[O0]\s*S\s*A\s*[I1]\s*R\s*E\s*S"
NORM = [
    (rf"\bAM\s*EMBASSY\s+{BA}", "Embajada Buenos Aires"),
    (rf"\bAM\s*CONSUL(?:ATE)?\s+{BA}", "Consulado Buenos Aires"),
    (r"\bAM\s*EMBASSY\s+([A-Z][A-Z ]+?)\b(?:\s*$)", lambda m: "Embajada " + m[1].title()),
    (r"\bAM\s*CONSUL(?:ATE)?\s+([A-Z][A-Z ]+?)\b(?:\s*$)", lambda m: "Consulado " + m[1].title()),
    (r"\bSEC\s*STATE\s+WASH\s*[DO0][CG]\b|\bSECSTATE\b", "State Washington"),
    (r"\bDIRECTOR\W*(?:,\s*)?FBI\b|\bDIRECTOR,?\s+F\.?B\.?I\.?", "Director FBI"),
    (rf"\bUSDAO\s+{BA}", "Agregaduría de Defensa Buenos Aires"),
    (r"\bDIA\s+WASH\s*[DO0]C\b", "DIA Washington"),
    (r"\bUSMISSION\s+USUN\s+NEW\s*YORK\b|\bUSUN\s+NEW\s*YORK\b", "Misión ONU Nueva York"),
    (r"\bUSCINCSO\b.*", "USCINCSO"),
    (r"\bCIA\b|DIRECTOR\s+OF\s+CENTRAL\s+INTELLIGENCE|\bDCI\b", "CIA"),
    (r"\bWHITE\s*HOUSE\b|\bWHITEHOUSE\b", "Casa Blanca"),
]
NORM = [(re.compile(a, re.I), b) for a, b in NORM]
PREC = re.compile(r"\b(IMMEDIATE|PRIORITY|ROUTINE|FLASH|NIACT|INFO)\b.*$|\s+\d[\d\s@]*$", re.I)

def norm_ent(s):
    s = re.sub(r"[^\w\s.,&'/-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .,-")
    s = PREC.sub("", s).strip(" .,-")
    if len(s) < 3:
        return None
    for rx, rep in NORM:
        m = rx.search(s)
        if m:
            return rep(m) if callable(rep) else rep
    return s[:80]

# FM/FROM/TO en mayúsculas, o "From:"/"To:" con dos puntos: así no entran "to"/"from" de la prosa
R_FM = re.compile(r"^[^\w\n]{0,3}(?:(?:FM|FROM)\s*[:;|.]?[ \t]+|From\s*:[ \t]*)(.*)$", re.M)
R_TO = re.compile(r"^[^\w\n]{0,3}(?:TO\s*[:;|.]?[ \t]+|To\s*:[ \t]*)(.*)$", re.M)
R_BASURA = re.compile(r"CLASSIFICATION|SUBJECT|\bUSC\b|\(b\)|\bb\s*\d|NAME,?\s+ADDRESS|^\W*\d", re.I)

def entidad(rx, t):
    for m in rx.finditer(t):
        sig = t[m.end():].lstrip("\n").split("\n", 1)[0]   # si la línea quedó vacía o con ruido, probar la siguiente
        for c in (m[1], sig):
            v = norm_ent(c)
            if v and not R_BASURA.search(v):
                return v
    return None

# ---- términos
TERMINOS = {
    "montoneros": r"montoner", "erp": r"(?-i:\bERP\b)|Ej[eé]rcito Revolucionario del Pueblo|People'?s Revolutionary Army",
    "condor": r"\bc[oó]ndor\b", "videla": r"videla", "massera": r"massera", "viola": r"(?-i:\bVIOLA\b|\bViola\b)",
    "galtieri": r"galtieri", "desaparecidos": r"desaparecid|disappear", "malvinas": r"malvinas|falkland",
    "mundial": r"world\s*cup|copa\s+del\s+mundo|mundial\s*'?\s*(?:de\s+f[uú]tbol|78|1978)",
    "cidh": r"\bCIDH\b|\bIACHR\b|inter-?american\s+commission\s+on\s+human|comisi[oó]n\s+interamericana",
    "timerman": r"timerman", "walsh": r"\bwalsh\b", "santucho": r"santucho", "nuclear": r"nuclear", "beagle": r"beagle",
}
TERMINOS = {k: re.compile(v, re.I) for k, v in TERMINOS.items()}
R_ARG = re.compile(r"argentin|buenos\s+aires", re.I)
R_NUM = re.compile(r"\bDoc\s*No\.?\s*(C\d{6,9})|\b(C0\d{7})\b|DOCID-(\d+)", re.I)


def procesar():
    pag = pd.read_csv(os.path.join(AQUI, "paginas.csv.gz"), dtype={"codigo_retencion": str, "texto": str})
    pag["texto"] = pag["texto"].fillna("")
    docs = pd.read_csv(os.path.join(AQUI, "documentos.csv"))
    filas = []
    for (ag, arch), g in pag.groupby(["agencia", "archivo"], sort=False):
        g = g.sort_values("pagina")
        nr = g[g.retenida == 0]
        dos = nr.head(2)
        t12 = "\n".join(dos.texto)
        todo = "\n".join(g.texto)
        cods = sorted({c for x in g.codigo_retencion.dropna() for c in x.split(";")})
        baja = ((g.confianza < CONF_MIN) | (g.palabras_dic < DIC_MIN)).sum()
        lang = g.lang.mode().iloc[0] if g.lang.notna().any() else None
        f, ff = fecha_doc(t12, arch)
        p1 = dos.texto.iloc[0] if len(dos) else ""
        m = R_NUM.search(t12) or R_NUM.search(arch)
        cd = es_cia_dod(ag)
        tit = titulo(arch) if cd else None
        tp, tpf = tipo_doc(p1[:1500], t12, lang), "texto"
        if tp == "otro":
            tp2 = tipo_plantilla(ag, arch, p1) if cd else None
            tp, tpf = (tp2, "plantilla") if tp2 else ("otro", None)
        cl, clf = clasificacion(t12), "texto"
        if cl is None:
            cl = clasificacion_fuzzy(p1) if cd else None
            clf = "fuzzy" if cl else None
        asu = asunto(t12)
        asf = "texto" if asu else None
        em, de = entidad(R_FM, t12), entidad(R_TO, t12)
        r = dict(agencia=ag, archivo=arch, num_doc=next((x for x in m.groups() if x), None) if m else None,
                 titulo=tit, paginas=len(g), paginas_retenidas=int(g.retenida.sum()),
                 codigos_retencion=";".join(cods) or None,
                 paginas_calidad_baja=int(baja), lang_dominante=lang, fecha_doc=f, fecha_fuente=ff,
                 tipo=tp, tipo_fuente=tpf, clasificacion=cl, clasificacion_fuente=clf, asunto=asu, asunto_fuente=asf,
                 emisor=em, emisor_fuente="texto" if em else None,
                 destinatario=de, destinatario_fuente="texto" if de else None,
                 dorg_doc_id=None, dorg_tema_es=None,
                 menciona_argentina=int(bool(R_ARG.search(todo))))
        for k, rx in TERMINOS.items():
            r[k] = int(bool(rx.search(todo)))
        r["_p1"] = p1[:600]
        filas.append(r)
    meta = pd.DataFrame(filas)
    # documentos sin páginas en paginas.csv (si los hubiera)
    faltan = docs.merge(meta[["agencia", "archivo"]], how="left", indicator=True).query("_merge=='left_only'")
    return meta, len(docs), len(faltan)


# ---- cruce con desclasificados.org.ar (indexación humana)
DORG_AG = {"1 National Archives": "Archives", "2 Central Intelligence Agency": "CIA",
           "3 Department of Defense (Army)": "DOD_ARMY",
           "4 Department of Defense Defense Intelligence Agency Part 1": "DOD_DIA1",
           "5 Department of Defense Defense Intelligence Agency Part 2": "DOD_DIA2",
           "6 Department of Defense Defense Intelligence Agency Part 3": "DOD_DIA3",
           "8 Department of Defense (Navy)": "DOD_NAVY",
           "9 Department of Defense (Office of the Secretary of Defense Part 1)": "DOD_OSD1",
           "15 Department of Justice": "DOJ", "16 Federal Bureau of Investigation": "FBI",
           "17 Department of State": "State"}
DORG_TIPO = {"cable": "telegram/cable", "telegram": "telegram/cable", "teletype": "telegram/cable",
             "message": "message", "memorandum": "memorandum", "memo of conversation": "memorandum",
             "news article/clippings": "newspaper clipping", "letter": "letter", "letter official-informal": "letter",
             "intelligence synopsis/summary": "intelligence report", "airgram": "airgram"}
VACIO = re.compile(r"^\s*(?:indefinido|no corresponde|otra comunicaci[oó]n|n/?a|-)?\s*$", re.I)

def clave(s):
    return re.sub(r"\s+", " ", re.sub(r"\.pdf$", "", str(s).strip(), flags=re.I)).lower()

def limpio(s):
    s = "" if pd.isna(s) else re.sub(r"\s+", " ", str(s)).strip()
    return None if VACIO.match(s) else s

def cargar_dorg():
    d = pd.read_csv(os.path.join(AQUI, "desclasificados_org.csv"), dtype=str)
    d["agencia"] = d["Agencia desclasificadora"].str.strip().map(DORG_AG)
    d["k"] = d["Nombre del documento"].map(clave)
    # Documentos complejos: varias piezas con el mismo PDF. Se usa la pieza principal (P), si no la que no tiene sufijo.
    suf = d["Doc ID"].fillna("").str.strip().str.extract(r"\s([PSA])$")[0]
    d["_prio"] = suf.map({"P": 0, "S": 2, "A": 2}).fillna(1)
    d = d.sort_values("_prio", kind="stable").drop_duplicates(["agencia", "k"])
    tema = d["Tema declarado"].fillna("")
    d["tema_en"] = tema.str.extract(r"⛉([^⛊]*)")[0].map(limpio)
    d["tema_es"] = tema.str.extract(r"⛊(.*)", flags=re.S)[0].map(limpio)
    y = pd.to_numeric(d["Año [aaaa]"], errors="coerce")
    fe = pd.to_datetime(d["Fecha [ddmmaa]"].str.strip(), format="%d/%m/%Y", errors="coerce")
    d["fecha"] = fe.dt.strftime("%Y-%m-%d")
    d.loc[d.fecha.isna() & y.between(1900, 2100), "fecha"] = y.astype("Int64").astype(str)
    t = d["Tipo de documento"].map(limpio)
    d["tipo_d"] = t.map(lambda x: DORG_TIPO.get(x.lower(), x.lower()) if x else None)
    for c, n in [("Emisor", "emisor_d"), ("Receptor", "receptor_d")]:
        d[n] = d[c].map(limpio)
    d["doc_id"] = d["Doc ID"].str.strip()
    return d[["agencia", "k", "doc_id", "fecha", "tipo_d", "emisor_d", "receptor_d", "tema_en", "tema_es"]]


def cruce(meta):
    d = cargar_dorg()
    meta = meta.copy()
    meta["k"] = meta.archivo.map(lambda a: clave(os.path.basename(a.replace("\\", "/"))))
    unico = ~meta.duplicated(["agencia", "k"], keep=False)   # nombres repetidos dentro de la agencia: no se cruzan
    j = meta[unico].reset_index().merge(d, on=["agencia", "k"]).set_index("index")
    # a. validación de fechas antes de completar
    a = j[j.fecha_doc.notna() & j.fecha.notna()]
    a = a.assign(y=a.fecha_doc.str[:4] == a.fecha.str[:4])
    am = a[(a.fecha_doc.str.len() >= 7) & (a.fecha.str.len() >= 7)]
    am = am.assign(ym=am.fecha_doc.str[:7] == am.fecha.str[:7])
    def tab(by):
        t = pd.DataFrame({"cruzan": j.groupby(by).size(), "con fecha en ambos": a.groupby(by).size(),
                          "% año igual": a.groupby(by).y.mean().mul(100).round(1),
                          "con mes en ambos": am.groupby(by).size(),
                          "% año-mes igual": am.groupby(by).ym.mean().mul(100).round(1)})
        return t.fillna(0).to_markdown()
    tot = (f"Total: {len(j)} cruzan; año igual {a.y.mean()*100:.1f}% (n={len(a)}); "
           f"año-mes igual {am.ym.mean()*100:.1f}% (n={len(am)}).")
    L = ["# Validación de fechas contra desclasificados.org.ar", "",
         "Cruce por nombre de archivo normalizado (minúsculas, sin .pdf, espacios colapsados) dentro de la misma agencia. "
         "En documentos complejos (varias piezas con el mismo PDF) se toma la pieza principal (Doc ID con P). "
         "Se compara nuestra fecha_doc (reglas sobre el OCR, antes de completar nada) con su \"Fecha\" o \"Año\".", "",
         tot, "", "## Por agencia", "", tab("agencia"), "", "## Por fuente de nuestra fecha", "", tab("fecha_fuente"), "",
         "## Ejemplos de desacuerdo de año (20)", "",
         a[~a.y][["agencia", "k", "fecha_doc", "fecha_fuente", "fecha", "doc_id"]].head(20)
         .rename(columns={"k": "nombre", "fecha": "fecha_dorg"}).set_index("agencia").to_markdown(), ""]
    open(os.path.join(AQUI, "validacion_desclasificados_org.md"), "w", encoding="utf-8").write("\n".join(L))
    # b. completar vacíos sin pisar nuestros valores
    F = "desclasificados.org.ar"
    meta.loc[j.index, "dorg_doc_id"] = j.doc_id
    meta.loc[j.index, "dorg_tema_es"] = j.tema_es
    for col, src, fu in [("fecha_doc", "fecha", "fecha_fuente"), ("emisor", "emisor_d", "emisor_fuente"),
                         ("destinatario", "receptor_d", "destinatario_fuente"), ("asunto", "tema_en", "asunto_fuente")]:
        idx = j.index[meta.loc[j.index, col].isna().values & j[src].notna().values]
        meta.loc[idx, col] = j.loc[idx, src]
        meta.loc[idx, fu] = F
    idx = j.index[(meta.loc[j.index, "tipo"] == "otro").values & j.tipo_d.notna().values]
    meta.loc[idx, "tipo"] = j.loc[idx, "tipo_d"]
    meta.loc[idx, "tipo_fuente"] = F
    # CIA: el título (nombre de archivo, a veces truncado a 25 letras) hace de asunto solo si sigue vacío
    idx = meta.index[meta.agencia.eq("CIA") & meta.asunto.isna() & meta.titulo.notna()]
    meta.loc[idx, "asunto"] = meta.loc[idx, "titulo"]
    meta.loc[idx, "asunto_fuente"] = "nombre_archivo"
    return meta.drop(columns="k"), j


CAMPOS = ["fecha_doc", "tipo_info", "clasificacion", "asunto", "emisor", "destinatario"]

def md(df):
    df = df.reset_index()
    filas = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    filas += [" | ".join("" if pd.isna(v) else str(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join("| " + f + " |" for f in filas)

pd.DataFrame.to_markdown = md   # evita depender de tabulate
pd.Series.to_markdown = lambda s: md(s.to_frame())


def cov(m):
    """% de docs con dato: total, CIA y DoD."""
    p = pd.DataFrame({"fecha_doc": m.fecha_doc.notna(), "tipo≠otro": m.tipo.ne("otro"),
                      "clasificacion": m.clasificacion.notna(), "asunto": m.asunto.notna(), "emisor": m.emisor.notna(),
                      "destinatario": m.destinatario.notna()})
    g = {"Total": m.agencia.notna(), "CIA": m.agencia.eq("CIA"), "DoD": m.agencia.str.startswith("DOD_")}
    return pd.DataFrame({k: p[v].mean().mul(100).round(1) for k, v in g.items()}).T


def cobertura(meta, n_docs, n_faltan, antes=None, j=None):
    m = meta.copy()
    m["tipo_info"] = m.tipo.ne("otro")
    pres = m[CAMPOS].notna() & m[CAMPOS].ne(False)
    pres["anio"] = m.fecha_doc.str[:4]
    pres["agencia"], pres["tipo"] = m.agencia, m.tipo
    def tabla(by):
        t = pres.groupby(by)[CAMPOS].mean().mul(100).round(1)
        t.insert(0, "docs", pres.groupby(by).size())
        return t.rename(columns={"tipo_info": "tipo≠otro"}).to_markdown()
    L = ["# Cobertura de metadatos (fase 2, reglas)", "",
         f"Documentos en documentos.csv: {n_docs}; con páginas y procesados: {len(m)}; sin páginas: {n_faltan}.",
         f"Calidad baja = página con confianza OCR < {CONF_MIN} o palabras_dic < {DIC_MIN} (umbrales finales de DECISIONES.md).",
         "Notas: num_doc (Doc No. de State/CIA o DOCID de Archives) es una columna extra para cruces. Los formularios "
         "FD-350 del FBI se clasifican como recorte de diario, no como airtel. Productos seriados de inteligencia "
         "(NID, NIE, Weekly Situation Report, DIA Intelligence Notice) cuentan como intelligence report. "
         "CIA y DoD: titulo = nombre del archivo limpio (vacío si es genérico, como \"Document 3-42\" o \"DIADIN 59-5A\"); "
         "en la CIA el título hace de asunto cuando falta. Clasificación aproximada (fuzzy, distancia ≤2; ≤1 para SECRET) solo en CIA y DoD, "
         "primeras 15 líneas de la página 1. Cada campo tiene columna *_fuente (texto, nombre_archivo, plantilla, fuzzy, "
         "desclasificados.org.ar). Los datos de desclasificados.org.ar solo completan vacíos; no pisan los nuestros. "
         "No se copian personas ni lugares mencionados. Validación de fechas: validacion_desclasificados_org.md.",
         ""]
    if j is not None:
        L += [f"Cruzan con desclasificados.org.ar: {len(j)} documentos.", "",
              j.groupby("agencia").size().to_frame("docs").to_markdown(), ""]
    if antes is not None:
        L += ["## Antes y después (% docs con dato)", "", "### v1 (solo reglas, documentos_meta_v1.csv)", "",
              cov(antes).to_markdown(), "", "### v2 (reglas nuevas + desclasificados.org.ar)", "", cov(meta).to_markdown(),
              "", "### Fuente de cada campo (v2)", "",
              pd.DataFrame({c: m[c].fillna("(sin dato)").value_counts() for c in
                            ["tipo_fuente", "clasificacion_fuente", "asunto_fuente", "emisor_fuente",
                             "destinatario_fuente"]}).fillna(0).astype(int).to_markdown(), ""]
    L += ["## Total", "", pres[CAMPOS].mean().mul(100).round(1).rename({"tipo_info": "tipo≠otro"}).to_frame("% docs").to_markdown(),
         "", "## Por agencia", "", tabla("agencia"), "", "## Por tipo", "", tabla("tipo"), "",
         "## Fuente de la fecha", "", m.fecha_fuente.fillna("(sin fecha)").value_counts().to_frame("docs").to_markdown(),
         "", "## Clasificación", "", m.clasificacion.fillna("(sin dato)").value_counts().to_frame("docs").to_markdown(),
         "", "## fecha_doc por año", "", m.fecha_doc.str[:4].fillna("(sin fecha)").value_counts().sort_index().to_frame("docs").to_markdown(),
         "", "## Términos (docs con al menos una mención)", "",
         m[list(TERMINOS) + ["menciona_argentina"]].sum().to_frame("docs").to_markdown(), ""]
    open(os.path.join(AQUI, "cobertura.md"), "w", encoding="utf-8").write("\n".join(L))


def muestra(meta):
    n_ag = meta.agencia.nunique()
    # 60 docs estratificados: asignación proporcional con al menos 1 por agencia
    cuota = (meta.agencia.value_counts() / len(meta) * 60).clip(lower=1).round().astype(int)
    while cuota.sum() > 60:
        cuota[cuota.idxmax()] -= 1
    while cuota.sum() < 60:
        cuota[cuota.idxmax()] += 1
    partes = [meta[meta.agencia == a].sample(min(k, (meta.agencia == a).sum()), random_state=20261210)
              for a, k in cuota.items()]
    s = pd.concat(partes).rename(columns={"_p1": "pagina1_600"})
    s.to_csv(os.path.join(AQUI, "validacion_muestra.csv"), index=False, encoding="utf-8-sig")
    return n_ag


if __name__ == "__main__":
    meta, n_docs, n_faltan = procesar()
    meta, j = cruce(meta)
    meta.drop(columns="_p1").to_csv(os.path.join(AQUI, "documentos_meta.csv"), index=False, encoding="utf-8")
    v1 = os.path.join(AQUI, "documentos_meta_v1.csv")
    cobertura(meta, n_docs, n_faltan, pd.read_csv(v1) if os.path.exists(v1) else None, j)
    muestra(meta)
    c = meta[["fecha_doc", "clasificacion", "asunto", "emisor", "destinatario"]].notna().mean().mul(100).round(1)
    print(len(meta), "docs;", c.to_dict(), "tipo!=otro", round(meta.tipo.ne("otro").mean() * 100, 1))
    print(meta.tipo.value_counts().to_dict())
