# -*- coding: utf-8 -*-
"""
Procesador del Argentina Declassification Project (ADP).

Descarga los ZIP por agencia, los descomprime y hace OCR página por página
con checkpoint en SQLite (estado.db). Reanudable: si se corta, sigue donde quedó.

Uso:   pythonw procesar.py          (normal, sin ventana)
       python  procesar.py --prueba (con salida en consola)
Parar: crear el archivo DETENER en esta carpeta (para ordenado), o matar el PID de procesar.pid.
"""
import os, sys, re, io, json, time, csv, glob, hashlib, sqlite3, zipfile, queue, threading
import logging, traceback, statistics, ctypes, shutil
import urllib.request
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool, freeze_support

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(AQUI)                       # desclasificados_dictadura
CFG_PATH = os.path.join(AQUI, "config.json")
DB_PATH = os.path.join(BASE, "estado.db")
CORPUS = os.path.join(BASE, "corpus")
ZIPS = os.path.join(CORPUS, "_zips")
TEXTOS = os.path.join(BASE, "textos")
TESSDATA = os.path.join(BASE, "tessdata")
TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
DETENER = os.path.join(AQUI, "DETENER")
PIDFILE = os.path.join(AQUI, "procesar.pid")
LOCKFILE = os.path.join(AQUI, "procesar.lock")
ART = timezone(timedelta(hours=-3))                # hora argentina (sin horario de verano)

log = logging.getLogger("adp")


def ahora_ar():
    return datetime.now(ART)


def lp(p):
    """Ruta larga de Windows (evita el límite de 260 caracteres)."""
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p


# ----------------------------------------------------------------------------- config
_cfg_lock = threading.Lock()


def cargar_cfg():
    with _cfg_lock:
        with open(CFG_PATH, encoding="utf-8") as f:
            return json.load(f)


def guardar_cfg_claves(cambios):
    """Relee config.json y cambia solo estas claves (para no pisar ediciones manuales)."""
    with _cfg_lock:
        with open(CFG_PATH, encoding="utf-8") as f:
            c = json.load(f)
        c.update(cambios)
        tmp = CFG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CFG_PATH)
        return c


# ----------------------------------------------------------------------------- base de datos
ESQUEMA = """
CREATE TABLE IF NOT EXISTS paginas(
  agencia TEXT, archivo TEXT, pagina INTEGER, estado TEXT DEFAULT 'pendiente',
  metodo TEXT, lang TEXT, confianza REAL, palabras_dic REAL, chars INTEGER, segundos REAL,
  retenida INTEGER DEFAULT 0, texto TEXT,
  idioma TEXT, prop_es REAL, prop_en REAL, calidad TEXT, codigos TEXT, agencia_retiene TEXT,
  intentos INTEGER DEFAULT 0, error TEXT, ts TEXT,
  PRIMARY KEY(agencia, archivo, pagina));
CREATE INDEX IF NOT EXISTS ix_pag_estado ON paginas(estado);
CREATE TABLE IF NOT EXISTS documentos(
  agencia TEXT, archivo TEXT, paginas INTEGER, txt TEXT, escrito INTEGER DEFAULT 0, error TEXT,
  orden INTEGER, PRIMARY KEY(agencia, archivo));
CREATE TABLE IF NOT EXISTS descargas(
  zip TEXT PRIMARY KEY, agencia TEXT, bytes INTEGER, sha256 TEXT, pdfs INTEGER, estado TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS reintentos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, conf_antes REAL, conf_despues REAL, ts TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def conectar():
    con = sqlite3.connect(DB_PATH, timeout=120)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=120000")
    con.execute("PRAGMA synchronous=NORMAL")
    return con


def meta_get(con, k, d=None):
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else d


def meta_set(con, k, v):
    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))


# ----------------------------------------------------------------------------- worker (OCR)
_W = {}


def init_worker(tessdata):
    import pytesseract, wordfreq
    os.environ["OMP_THREAD_LIMIT"] = "1"
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except Exception:
        pass
    pytesseract.pytesseract.tesseract_cmd = TESSERACT
    _W["tess"] = pytesseract
    _W["tdir"] = tessdata
    # palabra -> puesto en el ranking de frecuencia (top 50.000 de cada idioma)
    _W["es"] = {w: i for i, w in enumerate(wordfreq.top_n_list("es", 50000))}
    _W["en"] = {w: i for i, w in enumerate(wordfreq.top_n_list("en", 50000))}


RE_PAL = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,}")
RE_RET1 = re.compile(r"\b(?:[bB]|\([bB]\))\s?\(?[1-9]\)?.{0,15}\b[Pp][Ee][Rr]\b\s+([A-Z]{2,5})")
RE_RET2 = re.compile(r"withheld|denied in full|pages?\s*withheld|exempt", re.I)
RE_COD1 = re.compile(r"\(?\b[bB]\)?\s?\(([1-9])\)(?:\(([A-Za-z])\))?")
RE_COD2 = re.compile(r"\b[bB]\s?([1-9])([A-Ea-e])?\b")


def proporciones(texto):
    pals = [p.lower() for p in RE_PAL.findall(texto)]
    if not pals:
        return 0.0, 0.0, 0.0, 0
    es, en = _W["es"], _W["en"]
    n = len(pals)
    # Las listas se superponen mucho (el top 50.000 español contiene ~65% de las palabras de un texto
    # en inglés), así que cada palabra se asigna al idioma donde es más frecuente.
    nes = nen = nbi = 0
    for p in pals:
        re_, rn = es.get(p), en.get(p)
        if re_ is None and rn is None:
            continue
        nbi += 1
        if rn is None or (re_ is not None and re_ < rn):
            nes += 1
        else:
            nen += 1
    pes, pen, pbi = nes / n, nen / n, nbi / n
    return pes, pen, pbi, n


def ocr(img, lang, psm=3):
    t = _W["tess"]
    d = t.image_to_data(img, lang=lang, config=f'--psm {psm} --tessdata-dir {_W["tdir"]}',
                        output_type=t.Output.DICT, timeout=300)
    lineas, confs, clave_ant, actual = [], [], None, []
    for i, w in enumerate(d["text"]):
        try:
            c = float(d["conf"][i])
        except Exception:
            c = -1
        w = (w or "").strip()
        if c < 0 or not w:
            continue
        clave = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        if clave != clave_ant and actual:
            lineas.append(" ".join(actual)); actual = []
            if clave_ant and clave[:2] != clave_ant[:2]:
                lineas.append("")
        clave_ant = clave
        actual.append(w)
        confs.append(c)
    if actual:
        lineas.append(" ".join(actual))
    texto = "\n".join(lineas).strip()
    return texto, (statistics.fmean(confs) if confs else 0.0)


def otsu(img):
    h = img.histogram()[:256]
    total = sum(h); sum_t = sum(i * h[i] for i in range(256))
    wb = sb = 0; best = 0; umbral = 127
    for i in range(256):
        wb += h[i]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += i * h[i]
        mb = sb / wb; mf = (sum_t - sb) / wf
        var = wb * wf * (mb - mf) ** 2
        if var > best:
            best, umbral = var, i
    return img.point(lambda p: 255 if p > umbral else 0)


def procesar_pagina(tarea):
    """tarea = (agencia, archivo, ruta_pdf, pagina(1-based), cfg_umbrales)"""
    import pypdfium2 as pdfium
    agencia, archivo, ruta, pagina, u = tarea
    t0 = time.time()
    r = dict(agencia=agencia, archivo=archivo, pagina=pagina, estado="hecho", metodo=None, lang=None,
             confianza=None, palabras_dic=None, chars=0, retenida=0, texto="", idioma=None,
             prop_es=None, prop_en=None, calidad=None, codigos=None, agencia_retiene=None,
             error=None, reintentos=[])
    try:
        pdf = pdfium.PdfDocument(lp(ruta))
        try:
            pg = pdf[pagina - 1]
            # 1) capa de texto real
            try:
                tp = pg.get_textpage(); txt = tp.get_text_range() or ""; tp.close()
            except Exception:
                txt = ""
            txt = txt.replace("\r\n", "\n").strip()
            alfa = sum(ch.isalpha() for ch in txt) / max(1, len(re.sub(r"\s", "", txt)))
            if len(txt) > u["texto_min_chars"] and alfa > u["texto_min_alfa"]:
                pes, pen, pbi, _ = proporciones(txt)
                r.update(metodo="texto", texto=txt, chars=len(txt), palabras_dic=pbi, prop_es=pes,
                         prop_en=pen, idioma="es" if pes > pen else "en", calidad="ok")
            else:
                # 2) primera pasada OCR
                img = pg.render(scale=u["dpi"] / 72, grayscale=True).to_pil().convert("L")
                texto, conf = ocr(img, "eng")
                lang = "eng"
                pes, pen, pbi, n = proporciones(texto)
                r.update(metodo="ocr", lang=lang)
                if len(texto) < 20:
                    r.update(texto=texto, chars=len(texto), confianza=conf, palabras_dic=pbi,
                             prop_es=pes, prop_en=pen, calidad="vacia")
                elif len(texto) < u["retencion_max_chars"] and (RE_RET1.search(texto) or RE_RET2.search(texto)):
                    # 3b) hoja de retención
                    cods = set()
                    for m in RE_COD1.finditer(texto):
                        cods.add("b" + m.group(1) + (m.group(2) or "").upper())
                    for m in RE_COD2.finditer(texto):
                        cods.add("b" + m.group(1) + (m.group(2) or "").upper())
                    ags = sorted(set(m.group(1) for m in RE_RET1.finditer(texto)))
                    r.update(retenida=1, texto=texto, chars=len(texto), confianza=conf, palabras_dic=pbi,
                             prop_es=pes, prop_en=pen, codigos=";".join(sorted(cods)) or None,
                             agencia_retiene=";".join(ags) or None, calidad="retenida")
                else:
                    # 3c) español
                    if u["es_activo"] and n >= 5 and (pes > pen or pes > u["umbral_es"]):
                        t2, c2 = ocr(img, "eng+spa")
                        r["reintentos"].append(("es", conf, c2))
                        if c2 > conf:
                            texto, conf, lang = t2, c2, "eng+spa"
                            pes, pen, pbi, n = proporciones(texto)
                    # 3d) calidad baja
                    calidad = "ok"
                    if u["calidad_activo"] and (conf < u["conf_min"] or pbi < u["dic_min"]):
                        img2 = pg.render(scale=u["dpi_reintento"] / 72, grayscale=True).to_pil().convert("L")
                        img2 = otsu(img2)
                        if conf < 50:
                            try:
                                t = _W["tess"]
                                osd = t.image_to_osd(img2, config=f'--psm 0 --tessdata-dir {_W["tdir"]}',
                                                     output_type=t.Output.DICT, timeout=60)
                                rot = int(osd.get("rotate", 0))
                                if rot and float(osd.get("orientation_conf", 0)) > 1.5:
                                    img2 = img2.rotate(-rot, expand=True, fillcolor=255)
                            except Exception:
                                pass
                        t3, c3 = ocr(img2, lang)
                        r["reintentos"].append(("calidad", conf, c3))
                        if c3 > conf:
                            texto, conf = t3, c3
                            pes, pen, pbi, n = proporciones(texto)
                        if conf < u["conf_min"] or pbi < u["dic_min"]:
                            calidad = "baja"
                    r.update(texto=texto, chars=len(texto), confianza=conf, palabras_dic=pbi, lang=lang,
                             prop_es=pes, prop_en=pen, idioma="es" if pes > pen else "en", calidad=calidad)
        finally:
            pdf.close()
    except Exception as e:
        r.update(estado="error", error=f"{type(e).__name__}: {e}"[:500])
    r["segundos"] = round(time.time() - t0, 2)
    return r


# ----------------------------------------------------------------------------- descargas y registro
def libre_gb():
    return shutil.disk_usage(BASE).free / 2**30


def csv_descargas(con):
    filas = con.execute("SELECT zip,bytes,sha256,pdfs,estado,ts FROM descargas ORDER BY ts").fetchall()
    with open(os.path.join(BASE, "descargas.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["zip", "bytes", "sha256", "pdfs", "estado", "fecha"]); w.writerows(filas)


def registrar_agencia(con, agencia, carpeta):
    import pypdfium2 as pdfium
    pdfs = []
    for raiz, _, archivos in os.walk(lp(carpeta)):
        for a in archivos:
            if a.lower().endswith(".pdf"):
                pdfs.append(os.path.join(raiz, a))
    pdfs.sort()
    usados = set(r[0] for r in con.execute("SELECT txt FROM documentos WHERE agencia=?", (agencia,)))
    base_lp = lp(carpeta)
    meta_set(con, f"carpeta:{agencia}", os.path.abspath(carpeta)); con.commit()
    tot = 0
    for i, p in enumerate(pdfs):
        rel = os.path.relpath(p, base_lp)
        if con.execute("SELECT 1 FROM documentos WHERE agencia=? AND archivo=?", (agencia, rel)).fetchone():
            continue
        nombre = os.path.splitext(os.path.basename(p))[0][:120]
        txt = nombre + ".txt"
        if txt in usados:
            txt = f"{nombre}__{hashlib.md5(rel.encode()).hexdigest()[:6]}.txt"
        usados.add(txt)
        try:
            d = pdfium.PdfDocument(p); n = len(d); d.close(); err = None
        except Exception as e:
            n, err = 0, f"{type(e).__name__}: {e}"[:300]
        con.execute("INSERT INTO documentos(agencia,archivo,paginas,txt,error,orden) VALUES(?,?,?,?,?,?)",
                    (agencia, rel, n, txt, err, i))
        con.executemany("INSERT OR IGNORE INTO paginas(agencia,archivo,pagina) VALUES(?,?,?)",
                        [(agencia, rel, k) for k in range(1, n + 1)])
        tot += n
        if i % 50 == 0:
            con.commit()
    con.commit()
    meta_set(con, f"registrada:{agencia}", carpeta); con.commit()
    log.info("Registrada %s: %d PDF nuevos, %d páginas nuevas", agencia, len(pdfs), tot)
    return len(pdfs)


def bajar(url, destino, total):
    parte = destino + ".part"
    for intento in range(1, 9):
        try:
            hecho = os.path.getsize(parte) if os.path.exists(parte) else 0
            if hecho >= total:
                break
            req = urllib.request.Request(url, headers={"Range": f"bytes={hecho}-"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                modo = "ab" if resp.status == 206 else "wb"
                with open(parte, modo) as f:
                    while True:
                        b = resp.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        if os.path.exists(DETENER):
                            raise InterruptedError("DETENER")
            if os.path.getsize(parte) >= total:
                break
        except InterruptedError:
            raise
        except Exception as e:
            espera = min(600, 15 * 2 ** intento)
            log.warning("Descarga %s intento %d falló: %s; reintento en %ds", url, intento, e, espera)
            time.sleep(espera)
    if os.path.getsize(parte) != total:
        raise IOError(f"tamaño {os.path.getsize(parte)} != {total}")
    os.replace(parte, destino)


def extraer(zp, carpeta):
    destino = os.path.abspath(carpeta)
    n = 0
    with zipfile.ZipFile(zp) as z:
        malo = z.testzip()
        if malo:
            raise IOError(f"CRC malo en {malo}")
        for m in z.infolist():
            ruta = os.path.abspath(os.path.join(destino, m.filename))
            if not (ruta + os.sep).startswith(destino + os.sep) and ruta != destino:
                log.warning("Ruta sospechosa en zip, se omite: %s", m.filename); continue
            if m.is_dir():
                os.makedirs(lp(ruta), exist_ok=True); continue
            os.makedirs(lp(os.path.dirname(ruta)), exist_ok=True)
            with z.open(m) as src, open(lp(ruta), "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            if m.filename.lower().endswith(".pdf"):
                n += 1
    return n


class Descargador(threading.Thread):
    """Registra fuentes locales y baja/descomprime/registra los ZIP, del más chico al más grande."""

    def __init__(self):
        super().__init__(daemon=True)
        self.estado = "iniciando"

    def run(self):
        try:
            self._run()
        except Exception:
            log.error("Descargador cayó:\n%s", traceback.format_exc())
            self.estado = "error"

    def _run(self):
        con = conectar()
        cfg = cargar_cfg()
        for ag, rel in cfg.get("fuentes_locales", {}).items():
            if not meta_get(con, f"registrada:{ag}"):
                self.estado = f"registrando {ag}"
                n = registrar_agencia(con, ag, os.path.join(BASE, rel))
                con.execute("INSERT OR REPLACE INTO descargas VALUES(?,?,?,?,?,?,?)",
                            (f"ADP_{ag}.zip", ag, None, None, n, "local:" + rel, ahora_ar().isoformat(timespec="seconds")))
                con.commit(); csv_descargas(con)
        # tamaños (HEAD) para ordenar
        tam = json.loads(meta_get(con, "tamanos", "{}"))
        for ag in cfg["agencias"]:
            if ag in tam or ag in cfg.get("fuentes_locales", {}):
                continue
            try:
                url = cfg["url_base"].replace("{X}", ag)
                h = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60).headers
                tam[ag] = int(h.get("Content-Length"))
            except Exception as e:
                log.warning("HEAD %s falló: %s", ag, e)
        meta_set(con, "tamanos", json.dumps(tam)); con.commit()
        for ag in sorted(tam, key=tam.get):
            if os.path.exists(DETENER):
                self.estado = "detenido"; return
            if meta_get(con, f"registrada:{ag}"):
                continue
            cfg = cargar_cfg()
            if not cfg.get("descargas_habilitadas"):
                self.estado = "deshabilitado"
                log.info("Descargas deshabilitadas en config.json: no se baja %s ni las siguientes", ag)
                return
            zp = os.path.join(ZIPS, f"ADP_{ag}.zip")
            carpeta = os.path.join(CORPUS, ag)
            os.makedirs(ZIPS, exist_ok=True)
            if not os.path.exists(zp):
                necesita = tam[ag] * 2.2 / 2**30 + 2
                while libre_gb() < necesita:
                    self.estado = f"sin espacio para {ag} ({libre_gb():.1f} GB libres, necesita {necesita:.1f})"
                    log.warning(self.estado); time.sleep(600)
                    if os.path.exists(DETENER):
                        return
                self.estado = f"bajando {ag}"
                log.info("Bajando %s (%d MB)", ag, tam[ag] // 2**20)
                bajar(cfg["url_base"].replace("{X}", ag), zp, tam[ag])
            self.estado = f"verificando {ag}"
            h = hashlib.sha256()
            with open(zp, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            sha = h.hexdigest()
            self.estado = f"descomprimiendo {ag}"
            npdf = extraer(zp, carpeta)
            con.execute("INSERT OR REPLACE INTO descargas VALUES(?,?,?,?,?,?,?)",
                        (f"ADP_{ag}.zip", ag, os.path.getsize(zp), sha, npdf, "descomprimido",
                         ahora_ar().isoformat(timespec="seconds")))
            con.commit()
            if libre_gb() < cfg.get("min_libre_gb_para_conservar_zips", 15):
                os.remove(zp)
                con.execute("UPDATE descargas SET estado='descomprimido; zip borrado (se puede volver a bajar)' WHERE zip=?",
                            (f"ADP_{ag}.zip",))
                con.commit()
            csv_descargas(con)
            self.estado = f"registrando {ag}"
            registrar_agencia(con, ag, carpeta)
        self.estado = "terminado"
        con.close()


# ----------------------------------------------------------------------------- salidas
def escribir_txt(con, agencia, archivo):
    txt = con.execute("SELECT txt FROM documentos WHERE agencia=? AND archivo=?", (agencia, archivo)).fetchone()[0]
    filas = con.execute("SELECT pagina,texto,retenida FROM paginas WHERE agencia=? AND archivo=? ORDER BY pagina",
                        (agencia, archivo)).fetchall()
    d = os.path.join(TEXTOS, agencia); os.makedirs(d, exist_ok=True)
    with open(lp(os.path.join(d, txt)), "w", encoding="utf-8") as f:
        f.write(f"# {agencia} / {archivo}\n\n")
        for p, t, ret in filas:
            f.write(f"=== página {p} ===\n")
            if ret:
                f.write("[HOJA DE RETENCIÓN]\n")
            f.write((t or "") + "\n\n")
    con.execute("UPDATE documentos SET escrito=1 WHERE agencia=? AND archivo=?", (agencia, archivo))


def doc_completo(con, agencia, archivo):
    return con.execute("SELECT COUNT(*) FROM paginas WHERE agencia=? AND archivo=? AND estado NOT IN ('hecho','error_final')",
                       (agencia, archivo)).fetchone()[0] == 0


MESES = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|Ene|Abr|Ago|Dic)[a-z]*\.?"
RE_FECHAS = [re.compile(x, re.I) for x in [
    rf"\b{MESES}\s+\d{{1,2}},?\s+(?:19|20)\d{{2}}\b",
    rf"\b\d{{1,2}}\s+(?:de\s+)?{MESES}\s+(?:de\s+)?(?:19|20)?\d{{2}}\b",
    r"\b\d{1,2}/\d{1,2}/(?:19\d{2}|[4-9]\d)\b",
    r"\b(?:19[4-9]\d)-\d{2}-\d{2}\b"]]


def primera_fecha(texto):
    t = (texto or "")[:1500]
    mejor = None
    for rx in RE_FECHAS:
        m = rx.search(t)
        if m and (mejor is None or m.start() < mejor.start()):
            mejor = m
    return mejor.group(0) if mejor else ""


def stats(con):
    q = lambda s, *a: con.execute(s, a).fetchone()[0]
    s = {}
    s["total"] = q("SELECT COUNT(*) FROM paginas")
    s["hechas"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho'")
    s["errores"] = q("SELECT COUNT(*) FROM paginas WHERE estado IN ('error','error_final')")
    s["retenidas"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND retenida=1")
    s["legibles"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND calidad='ok'")
    s["baja"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND calidad='baja'")
    s["vacias"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND calidad='vacia'")
    s["espanol"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND idioma='es'")
    s["texto_directo"] = q("SELECT COUNT(*) FROM paginas WHERE estado='hecho' AND metodo='texto'")
    s["por_agencia"] = [dict(agencia=a, total=t, hechas=h) for a, t, h in con.execute(
        "SELECT agencia,COUNT(*),SUM(estado='hecho') FROM paginas GROUP BY agencia ORDER BY MIN(rowid)")]
    return s


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "—"


def escribir_estado(con, inicio, hechas_inicio, desc, fin=False):
    s = stats(con)
    cfg = cargar_cfg()
    tam = json.loads(meta_get(con, "tamanos", "{}"))
    registradas = {a["agencia"] for a in s["por_agencia"]}
    # páginas estimadas de lo que falta bajar: páginas por byte de lo ya registrado
    bytes_reg = sum(r[0] or 0 for r in con.execute("SELECT bytes FROM descargas WHERE bytes IS NOT NULL"))
    bytes_reg += 225228593 if "FBI" in registradas and not con.execute(
        "SELECT bytes FROM descargas WHERE agencia='FBI' AND bytes IS NOT NULL").fetchone() else 0
    ppb = s["total"] / bytes_reg if bytes_reg else 0
    falta_bytes = sum(v for k, v in tam.items() if k not in registradas)
    est_extra = int(falta_bytes * ppb)
    mins = (datetime.now() - inicio).total_seconds() / 60
    ritmo = (s["hechas"] - hechas_inicio) / mins if mins > 0.5 else 0
    pend = s["total"] - s["hechas"] - s["errores"]
    eta_txt = "—"
    if ritmo > 0:
        eta_local = (pend + (est_extra if cfg.get("descargas_habilitadas") else 0)) / ritmo
        eta_txt = (ahora_ar() + timedelta(minutes=eta_local)).strftime("%d/%m %H:%M") + " (hora argentina)"
    ocr_hechas = s["hechas"] - s["retenidas"]
    lineas = [f"# {'FIN — ' if fin else ''}Estado del procesamiento ADP",
              f"Actualizado: {ahora_ar():%d/%m/%Y %H:%M} (hora argentina)", "",
              f"- Páginas hechas: **{s['hechas']:,} / {s['total']:,}** registradas ({pct(s['hechas'], s['total'])})"
              + (f"; faltan bajar agencias con ~{est_extra:,} páginas estimadas" if est_extra else ""),
              f"- Ritmo (esta corrida): {ritmo:.1f} páginas/min",
              f"- Fin estimado: {eta_txt}",
              f"- Legibles (calidad ok): {pct(s['legibles'], ocr_hechas)} · calidad baja: {pct(s['baja'], ocr_hechas)} · vacías: {pct(s['vacias'], ocr_hechas)}",
              f"- Hojas de retención: {pct(s['retenidas'], s['hechas'])} ({s['retenidas']:,})",
              f"- En español: {pct(s['espanol'], ocr_hechas)}",
              f"- Con capa de texto (sin OCR): {s['texto_directo']:,}",
              f"- Errores: {s['errores']:,}",
              f"- Descargas: {desc.estado if desc else '—'} (habilitadas en config.json: {cfg.get('descargas_habilitadas')})",
              "", "## Por agencia", "", "| Agencia | Hechas | Total |", "|---|---|---|"]
    for a in s["por_agencia"]:
        lineas.append(f"| {a['agencia']} | {a['hechas']:,} | {a['total']:,} |")
    for k in sorted(tam, key=tam.get):
        if k not in registradas:
            lineas.append(f"| {k} | 0 | sin bajar ({tam[k] // 2**20} MB) |")
    lineas += ["", "## Umbrales actuales", "",
               f"español: {'activo' if cfg['es_activo'] else 'apagado'}, umbral {cfg['umbral_es']} · "
               f"calidad: {'activo' if cfg['calidad_activo'] else 'apagado'}, conf<{cfg['conf_min']} o dic<{cfg['dic_min']}",
               "", "Decisiones automáticas: ver DECISIONES.md"]
    with open(os.path.join(BASE, "ESTADO.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    s.update(ritmo_pag_min=round(ritmo, 2), fin_estimado=eta_txt, actualizado=ahora_ar().isoformat(timespec="seconds"),
             descargas=desc.estado if desc else None, paginas_estimadas_sin_bajar=est_extra)
    with open(os.path.join(BASE, "estado.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    return s, ritmo


def autoajuste(con):
    cfg = cargar_cfg()
    desde = int(meta_get(con, "autoajuste_desde_id", 0))
    filas = con.execute("SELECT id,tipo,conf_antes,conf_despues FROM reintentos WHERE id>?", (desde,)).fetchall()
    if not filas:
        return
    cambios, notas = {}, []
    for tipo in ("es", "calidad"):
        d = [b - a for _, t, a, b in filas if t == tipo]
        if len(d) < cfg["autoajuste_min_casos"]:
            continue
        antes = len(notas)
        poco = sum(x < 2 for x in d) / len(d)
        media = statistics.fmean(d)
        datos = f"{len(d)} reintentos, {100 * poco:.0f}% mejoraron <2 puntos, mejora media {media:+.1f}"
        if tipo == "es":
            if poco > 0.8:
                nuevo = round(cfg["umbral_es"] + 0.1, 2)
                if nuevo >= 0.9:
                    cambios["es_activo"] = False; notas.append(f"Reintento español APAGADO ({datos}).")
                else:
                    cambios["umbral_es"] = nuevo; notas.append(f"umbral_es {cfg['umbral_es']} → {nuevo} ({datos}).")
            elif media > 8:
                nuevo = round(max(0.1, cfg["umbral_es"] - 0.05), 2)
                if nuevo != cfg["umbral_es"]:
                    cambios["umbral_es"] = nuevo; notas.append(f"umbral_es {cfg['umbral_es']} → {nuevo} ({datos}).")
        else:
            if poco > 0.8:
                nc, nd = cfg["conf_min"] - 5, round(cfg["dic_min"] - 0.05, 2)
                if nc < 40:
                    cambios["calidad_activo"] = False; notas.append(f"Reintento de calidad APAGADO ({datos}).")
                else:
                    cambios.update(conf_min=nc, dic_min=nd)
                    notas.append(f"conf_min {cfg['conf_min']} → {nc}, dic_min {cfg['dic_min']} → {nd} (dispara menos; {datos}).")
            elif media > 8:
                nc, nd = min(80, cfg["conf_min"] + 5), round(min(0.75, cfg["dic_min"] + 0.05), 2)
                if (nc, nd) != (cfg["conf_min"], cfg["dic_min"]):
                    cambios.update(conf_min=nc, dic_min=nd)
                    notas.append(f"conf_min {cfg['conf_min']} → {nc}, dic_min {cfg['dic_min']} → {nd} (dispara más; {datos}).")
        if len(notas) == antes:
            notas.append(f"Sin cambios en reintento '{tipo}': {datos}.")
    meta_set(con, "autoajuste_desde_id", filas[-1][0]); con.commit()
    if cambios:
        guardar_cfg_claves(cambios)
    hechas = con.execute("SELECT COUNT(*) FROM paginas WHERE estado='hecho'").fetchone()[0]
    ruta = os.path.join(BASE, "DECISIONES.md")
    nuevo = not os.path.exists(ruta)
    with open(ruta, "a", encoding="utf-8") as f:
        if nuevo:
            f.write("# Decisiones automáticas del procesador\n\nCada 500 páginas el script mide cuánto mejoró la confianza "
                    "cada reintento y ajusta los umbrales. Lo escribe el script, no una persona.\n\n")
        for n in notas:
            f.write(f"- {ahora_ar():%d/%m/%Y %H:%M} (página {hechas:,}): {n}\n")
    for n in notas:
        log.info("Autoajuste: %s", n)


def finalizar(con, desc):
    for a, ar in con.execute("SELECT agencia,archivo FROM documentos WHERE escrito=0 AND paginas>0").fetchall():
        if doc_completo(con, a, ar):
            escribir_txt(con, a, ar)
    con.commit()
    with open(os.path.join(BASE, "documentos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["agencia", "archivo", "paginas", "paginas_retenidas", "codigos_retencion", "confianza_media",
                    "calidad", "lang_dominante", "primera_fecha_encabezado", "txt"])
        for a, ar, n, txt in con.execute("SELECT agencia,archivo,paginas,txt FROM documentos ORDER BY agencia,orden").fetchall():
            ps = con.execute("SELECT pagina,retenida,codigos,confianza,calidad,idioma,texto,metodo FROM paginas "
                             "WHERE agencia=? AND archivo=? ORDER BY pagina", (a, ar)).fetchall()
            ret = sum(p[1] for p in ps)
            cods = sorted({c for p in ps if p[2] for c in p[2].split(";")})
            confs = [p[3] for p in ps if p[3] is not None and not p[1] and p[4] != "vacia"]
            utiles = [p for p in ps if not p[1] and p[4] in ("ok", "baja")]
            baja = sum(p[4] == "baja" for p in utiles)
            calidad = "sin_texto" if not utiles else ("baja" if baja > len(utiles) / 2 else "ok")
            idi = [p[5] for p in utiles if p[5]]
            dom = max(set(idi), key=idi.count) if idi else ""
            fecha = next((primera_fecha(p[6]) for p in ps if not p[1] and primera_fecha(p[6])), "") if ps else ""
            w.writerow([a, ar, n, ret, ";".join(cods), round(statistics.fmean(confs), 1) if confs else "",
                        calidad, dom, fecha, txt])
    zp = os.path.join(BASE, "textos.zip")
    with zipfile.ZipFile(zp + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for raiz, _, archivos in os.walk(lp(TEXTOS)):
            for a in archivos:
                p = os.path.join(raiz, a)
                z.write(p, os.path.relpath(p, lp(BASE)))
    os.replace(zp + ".tmp", zp)
    s = stats(con)
    tam = json.loads(meta_get(con, "tamanos", "{}"))
    registradas = {x["agencia"] for x in s["por_agencia"]}
    faltan = [k for k in tam if k not in registradas]
    with open(os.path.join(BASE, "FIN.md"), "w", encoding="utf-8") as f:
        f.write(f"# Fin del procesamiento — {ahora_ar():%d/%m/%Y %H:%M} (hora argentina)\n\n")
        if faltan:
            f.write(f"**Parcial:** faltan bajar {len(faltan)} agencias ({', '.join(faltan)}). Estado de descargas: {desc.estado}.\n"
                    "Para seguir: poner \"descargas_habilitadas\": true en pipeline\\config.json y relanzar.\n\n")
        ocr_h = s["hechas"] - s["retenidas"]
        f.write(f"- Páginas procesadas: {s['hechas']:,} de {s['total']:,} (errores: {s['errores']:,})\n"
                f"- Documentos: {con.execute('SELECT COUNT(*) FROM documentos').fetchone()[0]:,}\n"
                f"- Hojas de retención: {s['retenidas']:,} ({pct(s['retenidas'], s['hechas'])})\n"
                f"- Legibles: {pct(s['legibles'], ocr_h)} · calidad baja: {pct(s['baja'], ocr_h)} · vacías: {pct(s['vacias'], ocr_h)}\n"
                f"- En español: {pct(s['espanol'], ocr_h)}\n- Con capa de texto: {s['texto_directo']:,}\n\n"
                "| Agencia | Hechas | Total |\n|---|---|---|\n")
        for x in s["por_agencia"]:
            f.write(f"| {x['agencia']} | {x['hechas']:,} | {x['total']:,} |\n")
        f.write("\nSalidas: textos\\ (y textos.zip), documentos.csv, estado.db, DECISIONES.md, descargas.csv.\n")
    log.info("FIN escrito")


# ----------------------------------------------------------------------------- principal
def main():
    os.makedirs(CORPUS, exist_ok=True); os.makedirs(TEXTOS, exist_ok=True)
    logging.basicConfig(filename=os.path.join(AQUI, "procesar.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    if "--prueba" in sys.argv and sys.stdout:
        logging.getLogger().addHandler(logging.StreamHandler(sys.stdout))
    import msvcrt
    lockf = open(LOCKFILE, "a+")
    try:
        msvcrt.locking(lockf.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        log.info("Ya hay otra instancia corriendo; salgo."); return
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    k32 = ctypes.windll.kernel32
    k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)          # BELOW_NORMAL
    k32.SetThreadExecutionState(0x80000000 | 0x00000001)            # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    con = conectar(); con.executescript(ESQUEMA); con.commit()
    # páginas que quedaron "en curso" de una corrida cortada vuelven a pendiente (no hay estado en curso: nada que hacer)
    con.execute("UPDATE paginas SET estado='pendiente' WHERE estado='error' AND intentos<2")
    con.execute("UPDATE paginas SET estado='error_final' WHERE estado='error' AND intentos>=2")
    con.commit()
    cfg = cargar_cfg()
    nproc = max(1, min(cfg.get("procesos_max", 8), (os.cpu_count() or 2) - 1))
    log.info("Inicio. PID %d, %d procesos OCR, %.1f GB libres", os.getpid(), nproc, libre_gb())
    desc = Descargador(); desc.start()
    pool = Pool(nproc, initializer=init_worker, initargs=(TESSDATA,))
    resultados = queue.Queue()
    en_vuelo = set()
    rutas = {}
    inicio = datetime.now()
    hechas_inicio = con.execute("SELECT COUNT(*) FROM paginas WHERE estado='hecho'").fetchone()[0]
    ult_estado = 0.0
    ult_cfg = 0.0
    desde_ajuste = 0
    detenido = False
    umbrales = None

    def carpeta_agencia(ag):
        if not rutas.get(ag):
            rutas[ag] = meta_get(con, f"carpeta:{ag}")
        return rutas[ag]

    while True:
        if os.path.exists(DETENER):
            log.info("Archivo DETENER encontrado: paro ordenado."); detenido = True; break
        if time.time() - ult_cfg > 60 or umbrales is None:
            cfg = cargar_cfg(); ult_cfg = time.time()
            umbrales = {k: cfg[k] for k in ("dpi", "dpi_reintento", "texto_min_chars", "texto_min_alfa",
                                             "retencion_max_chars", "es_activo", "umbral_es", "calidad_activo",
                                             "conf_min", "dic_min")}
            if not desc.is_alive() and desc.estado == "deshabilitado" and cfg.get("descargas_habilitadas"):
                log.info("Descargas habilitadas: relanzo el descargador"); desc = Descargador(); desc.start()
        # cargar trabajo
        if len(en_vuelo) < nproc * 3:
            filas = con.execute(
                "SELECT p.agencia,p.archivo,p.pagina FROM paginas p JOIN documentos d USING(agencia,archivo) "
                "WHERE p.estado='pendiente' ORDER BY d.rowid, p.pagina LIMIT ?", (nproc * 6 + len(en_vuelo),)).fetchall()
            for ag, ar, pg in filas:
                if (ag, ar, pg) in en_vuelo or len(en_vuelo) >= nproc * 6:
                    continue
                ruta = os.path.join(carpeta_agencia(ag), ar)
                en_vuelo.add((ag, ar, pg))
                pool.apply_async(procesar_pagina, ((ag, ar, ruta, pg, umbrales),), callback=resultados.put,
                                 error_callback=lambda e, k=(ag, ar, pg): resultados.put(
                                     dict(agencia=k[0], archivo=k[1], pagina=k[2], estado="error", error=str(e)[:500],
                                          reintentos=[], segundos=0)))
        # recibir resultados
        try:
            r = resultados.get(timeout=5)
        except queue.Empty:
            r = None
        lote = []
        while r is not None:
            lote.append(r)
            try:
                r = resultados.get_nowait()
            except queue.Empty:
                r = None
        ts = ahora_ar().isoformat(timespec="seconds")
        docs = set()
        for r in lote:
            en_vuelo.discard((r["agencia"], r["archivo"], r["pagina"]))
            if r["estado"] == "error":
                con.execute("UPDATE paginas SET estado='error', error=?, intentos=intentos+1, ts=? "
                            "WHERE agencia=? AND archivo=? AND pagina=?",
                            (r.get("error"), ts, r["agencia"], r["archivo"], r["pagina"]))
                log.warning("Error %s/%s p%d: %s", r["agencia"], r["archivo"], r["pagina"], r.get("error"))
                continue
            con.execute("""UPDATE paginas SET estado='hecho', metodo=?, lang=?, confianza=?, palabras_dic=?, chars=?,
                segundos=?, retenida=?, texto=?, idioma=?, prop_es=?, prop_en=?, calidad=?, codigos=?, agencia_retiene=?,
                error=NULL, ts=? WHERE agencia=? AND archivo=? AND pagina=?""",
                        (r["metodo"], r["lang"], r["confianza"], r["palabras_dic"], r["chars"], r["segundos"],
                         r["retenida"], r["texto"], r["idioma"], r["prop_es"], r["prop_en"], r["calidad"], r["codigos"],
                         r["agencia_retiene"], ts, r["agencia"], r["archivo"], r["pagina"]))
            con.executemany("INSERT INTO reintentos(tipo,conf_antes,conf_despues,ts) VALUES(?,?,?,?)",
                            [(t, a, b, ts) for t, a, b in r["reintentos"]])
            docs.add((r["agencia"], r["archivo"]))
            desde_ajuste += 1
        if lote:
            con.commit()
            for a, ar in docs:
                if doc_completo(con, a, ar):
                    escribir_txt(con, a, ar)
            con.commit()
        if desde_ajuste >= cfg.get("autoajuste_cada", 500):
            desde_ajuste = 0
            try:
                autoajuste(con); ult_cfg = 0
            except Exception:
                log.error("autoajuste falló:\n%s", traceback.format_exc())
        if time.time() - ult_estado > cfg.get("estado_cada_min", 30) * 60 or (ult_estado == 0 and lote):
            try:
                s, ritmo = escribir_estado(con, inicio, hechas_inicio, desc)
                log.info("Estado: %d/%d páginas, %.1f pág/min, descargas: %s", s["hechas"], s["total"], ritmo, desc.estado)
            except Exception:
                log.error("estado falló:\n%s", traceback.format_exc())
            ult_estado = time.time()
        # ¿terminó?
        if not en_vuelo and not desc.is_alive():
            pend = con.execute("SELECT COUNT(*) FROM paginas WHERE estado='pendiente'").fetchone()[0]
            if pend == 0:
                errs = con.execute("SELECT COUNT(*) FROM paginas WHERE estado='error' AND intentos<2").fetchone()[0]
                if errs:
                    con.execute("UPDATE paginas SET estado='pendiente' WHERE estado='error' AND intentos<2"); con.commit()
                    continue
                con.execute("UPDATE paginas SET estado='error_final' WHERE estado='error'"); con.commit()
                break
    if detenido:
        pool.terminate()
    else:
        pool.close()
    pool.join()
    try:
        autoajuste(con)
    except Exception:
        log.error("autoajuste final falló:\n%s", traceback.format_exc())
    escribir_estado(con, inicio, hechas_inicio, desc, fin=not detenido)
    if not detenido:
        finalizar(con, desc)
    con.close()
    k32.SetThreadExecutionState(0x80000000)
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    log.info("Salgo (%s).", "detenido" if detenido else "terminado")


if __name__ == "__main__":
    freeze_support()
    try:
        main()
    except Exception:
        logging.getLogger("adp").error("Error fatal:\n%s", traceback.format_exc())
        raise
