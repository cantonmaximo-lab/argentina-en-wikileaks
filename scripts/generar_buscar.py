# Genera buscar.json (índice del buscador global) desde datos/. Uso: python generar_buscar.py (desde la raíz del repo)
import csv, gzip, json, re, sys
csv.field_size_limit(10**9)
ORDEN = ['amia','malvinas','antartida','ipr','antonini','energia','nuclear','deuda','campo','papeleras','triple','narco','ddhh','venezuela','cumbre','china','rusia','soja','monsanto']
casos = {}
with open('datos/casos_tematicos.csv', encoding='utf-8', newline='') as f:
    for r in csv.DictReader(f):
        casos.setdefault(r['ref_id'], set()).add(r['caso'])
CL = {'S': 'S', 'C': 'C', 'U': 'U'}
def origen(o):
    o = o or ''
    if o.startswith('Embassy '): return 'Emb. ' + o[8:]
    if o.startswith('Consulate '): return 'Cons. ' + o[10:]
    return o
def asunto(s):
    s = (s or '').strip()
    return s[:1].upper() + s[1:].lower() if s else ''
INI = re.compile(r'(?:^|\n|¶)[ \t]*(?:summary[ \t]*:?[ \t]*\n?[ \t]*-{3,}|1\.[ \t])', re.I)
def resumen(b):
    b = (b or '').replace('This record is a partial extract of the original cable. The full text of the original cable is not available.', '')
    m = INI.search(b)
    if m: b = b[m.start():]
    else:
        m = re.search(r'\n[ \t]*(?:subject|subj)[ \t]*:[^\n]*\n', b, re.I)
        if m: b = b[m.end():]
    b = re.sub(r'\s+', ' ', b.replace('¶', ' ')).strip()
    return b[:260]
filas = []
with gzip.open('datos/cables_argentina_2000_2010.csv.gz', 'rt', encoding='utf-8', newline='') as f:
    for r in csv.DictReader(f):
        c = (r['classification'] or 'U').strip().upper()[:1]
        filas.append([r['ref_id'], r['fecha'], origen(r['origin']), asunto(r['subject']), CL.get(c, 'U'),
                      [k for k in ORDEN if k in casos.get(r['ref_id'], ())], resumen(r['body'])])
with open('buscar.json', 'w', encoding='utf-8', newline='\n') as f:
    json.dump(filas, f, ensure_ascii=False, separators=(',', ':'))
print(len(filas), 'cables en buscar.json')
