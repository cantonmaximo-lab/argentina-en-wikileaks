"""Genera los datos del buscador estático.

Entrada: ../fase2/documentos_meta.csv, ../fase2/paginas.csv.gz y ../fase2/duplicados.csv (de fase2/duplicados.py)
No se publica el tema en castellano ni el "Tema declarado" de desclasificados.org.ar (son textos de su indexación):
de esa base solo quedan tres campos fácticos que completan vacíos (fecha, tipo, emisor), con atribución.
Salida:  datos/docs.json.gz         una fila por documento (metadatos + fuente de cada campo + relacionados)
         datos/texto/<AG>.json.gz   texto OCR de páginas legibles (se busca en el navegador)
         datos/baja/<AG>.json.gz    texto de páginas de calidad baja (solo se muestra en la ficha, no se busca)
Uso: python construir.py
"""
import gzip, json, os, re
from collections import defaultdict
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
F2 = AQUI.parent / "fase2"
OUT = AQUI / "datos"
CONF_MIN, DIC_MIN = 45, 0.35  # mismos umbrales que fase2/metadatos.py
TERMINOS = ["montoneros", "erp", "condor", "videla", "massera", "viola", "galtieri", "desaparecidos",
            "malvinas", "mundial", "cidh", "timerman", "walsh", "santucho", "nuclear", "beagle"]
DORG_OK = {"fecha", "tipo", "emisor"}  # únicos campos que se toman de desclasificados.org.ar
CAMPOS = [("fecha_doc", "fecha", "fecha_fuente"), ("tipo", "tipo", "tipo_fuente"),
          ("clasificacion", "clasif", "clasificacion_fuente"), ("asunto", "asunto", "asunto_fuente"),
          ("emisor", "emisor", "emisor_fuente"), ("destinatario", "receptor", "destinatario_fuente")]


def s(v):
    return None if pd.isna(v) else str(v).strip() or None


def limpiar(t):
    t = re.sub(r"[ \t\f\v]+", " ", t or "")
    t = re.sub(r" ?\n ?", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def main():
    d = pd.read_csv(F2 / "documentos_meta.csv").sort_values(["agencia", "archivo"]).reset_index(drop=True)
    p = pd.read_csv(F2 / "paginas.csv.gz")

    cont = defaultdict(int)
    ids = []
    for ag in d.agencia:
        cont[ag] += 1
        ids.append(f"{ag}-{cont[ag]}")
    d["id"] = ids
    clave = {(a, f): i for a, f, i in zip(d.agencia, d.archivo, d.id)}
    # duplicados: el documento queda en el buscador, marcado, y no se cuenta en línea de tiempo ni retratos
    dup = {}
    fdup = F2 / "duplicados.csv"
    if fdup.exists():
        for r in pd.read_csv(fdup).itertuples():
            dup[clave[(r.agencia, r.archivo)]] = clave[(r.canon_agencia, r.canon_archivo)]
    # asunto tomado del "Tema declarado" de desclasificados.org.ar: es un resumen escrito por su equipo; no se publica
    de_dorg = d.asunto_fuente.eq("desclasificados.org.ar")
    d.loc[de_dorg, ["asunto", "asunto_fuente"]] = None

    # grupos para "relacionados"
    carpeta = d.archivo.map(lambda x: os.path.dirname(x.replace("\\", "/")))
    base = d.archivo.map(lambda x: os.path.splitext(os.path.basename(x.replace("\\", "/")))[0])
    prefijo = base.map(lambda b: re.sub(r"[\s_\-.]*(part|pt|of)?[\s_\-.]*\d+[a-z]?$", "", b, flags=re.I).strip().lower())
    g_carp = d.groupby(carpeta).id.apply(list)
    g_pref = d.groupby([d.agencia, prefijo]).id.apply(list)
    g_fecha = d[d.fecha_doc.notna()].groupby([d.agencia, d.fecha_doc]).id.apply(list)

    docs = []
    for i, r in d.iterrows():
        rel = []
        def add(lista, motivo, tope):
            if lista is None or len(lista) < 2 or len(lista) > tope:
                return
            for x in lista:
                if x != r.id and x not in [y[0] for y in rel]:
                    rel.append([x, motivo])
        add(g_carp.get(carpeta[i]) if carpeta[i] else None, "mismo expediente", 60)
        if prefijo[i] and len(prefijo[i]) >= 4:
            add(g_pref.get((r.agencia, prefijo[i])), "mismo prefijo de archivo", 40)
        if s(r.fecha_doc) and len(str(r.fecha_doc)) == 10:
            add(g_fecha.get((r.agencia, r.fecha_doc)), "misma fecha y agencia", 40)
        bajas, tot = int(r.paginas_calidad_baja), int(r.paginas)
        cal = "buena" if bajas == 0 else ("baja" if bajas * 2 >= tot else "mixta")
        doc = dict(id=r.id, agencia=r.agencia, archivo=r.archivo.replace("\\", "/"), num=s(r.num_doc),
                   titulo=s(r.titulo), paginas=tot, pret=int(r.paginas_retenidas), codret=s(r.codigos_retencion),
                   pbaja=bajas, calidad=cal, lang=s(r.lang_dominante),
                   terminos=[t for t in TERMINOS if r[t]], arg=int(r.menciona_argentina),
                   dup=dup.get(r.id), fuente={}, rel=rel[:12])
        for col, k, fcol in CAMPOS:
            doc[k] = s(r[col])
            if doc[k] and s(r[fcol]):
                doc["fuente"][k] = s(r[fcol])
            # decisión de Max (10/12/2026): de desclasificados.org.ar solo se publican fecha, tipo y emisor, con atribución
            if doc["fuente"].get(k) == "desclasificados.org.ar" and k not in DORG_OK:
                doc[k] = None; del doc["fuente"][k]
        doc["anio"] = int(doc["fecha"][:4]) if doc["fecha"] and doc["fecha"][:4].isdigit() else None
        docs.append({k: v for k, v in doc.items() if v not in (None, [], {})})

    OUT.mkdir(exist_ok=True)
    (OUT / "docs.json.gz").write_bytes(gzip.compress(json.dumps(docs, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9))

    # texto por agencia: {doc_id: [[pagina, estado, texto], ...]}; estado 0 legible, 1 baja, 2 retenida
    p["doc"] = [clave[(a, f)] for a, f in zip(p.agencia, p.archivo)]
    p["baja"] = (p.confianza < CONF_MIN) | (p.palabras_dic < DIC_MIN) | p.confianza.isna()
    p = p.sort_values(["doc", "pagina"])
    for sub in ("texto", "baja"):
        (OUT / sub).mkdir(exist_ok=True)
    resumen = {}
    for ag, g in p.groupby("agencia"):
        buenos, malos = defaultdict(list), defaultdict(list)
        for doc, pag, baja, ret, txt in zip(g.doc, g.pagina, g.baja, g.retenida, g.texto):
            est = 2 if ret else (1 if baja else 0)
            (malos if baja else buenos)[doc].append([int(pag), est, limpiar(s(txt) or "")])
        for sub, dic in (("texto", buenos), ("baja", malos)):
            b = json.dumps(dic, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            (OUT / sub / f"{ag}.json.gz").write_bytes(gzip.compress(b, 9))
        resumen[ag] = [sum(len(v) for v in buenos.values()), sum(len(v) for v in malos.values())]
    (OUT / "indice.json").write_text(json.dumps(resumen), encoding="utf-8")
    tam = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"{len(docs)} documentos ({len(dup)} marcados como duplicados); páginas legibles/baja por agencia: {resumen}; datos/ = {tam/1e6:.1f} MB")


if __name__ == "__main__":
    main()
