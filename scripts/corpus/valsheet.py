import pandas as pd,re,json,random
from openpyxl import Workbook
from openpyxl.styles import Font,Alignment,PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
a=pd.read_csv('datos/cables_argentina_2000_2010.csv.gz',low_memory=False).set_index('ref_id')
ct=pd.read_csv('datos/casos_tematicos.csv')
pt=pd.read_csv('datos/partidos_cables.csv')
casos={c['k']:c for c in json.load(open('tmp/casos.json'))}
part={p['p']:p for p in json.load(open('tmp/partidos.json'))}
def body(i):
    b=str(a.loc[i,'body']); m=re.search(r'(?m)^\s*SUBJECT:',b); return b[m.end():] if m else b
def extract(i,rx):
    b=body(i); ps=[re.sub(r'\s+',' ',x).strip() for x in re.split(r'\n\s*\n',b) if x.strip()]
    r=re.compile(rx,re.I)
    for x in ps:
        m=r.search(x)
        if m:
            s=max(0,m.start()-250); return ('… ' if s else '')+x[s:m.end()+250]+(' …' if m.end()+250<len(x) else '')
    return ps[0][:500] if ps else ''
SHEETS=[('venezuela','Venezuela'),('cumbre','Cumbre Mar del Plata'),('china','China'),('rusia','Rusia'),('soja','Soja y commodities'),('PART','Partidos'),('amia','AMIA'),('antonini','Valija Antonini'),('campo','Conflicto del campo')]
wb=Workbook(); ins=wb.active; ins.title='Instrucciones'
txt=["Validación de filtros: ¿el cable trata el tema?","",
"Cada hoja tiene cables sorteados al azar (semilla 20261209) entre los que el filtro asignó a ese caso o partido.",
"1. Leé el asunto y el extracto. Si no alcanza, abrí el link al cable completo.",
"2. En la columna 'trata_el_tema' elegí: sí / no / parcial.",
"   sí = el cable habla del tema en relación con la Argentina (aunque sea en un párrafo).",
"   parcial = lo menciona al pasar o el vínculo con la Argentina es indirecto.",
"   no = el término aparece pero el cable no trata ese tema (homónimo, lista de países, otro país, etc.).",
"3. Si querés, anotá en 'nota' el motivo de un 'no'.",
"Prioridad: las 6 primeras hojas (casos nuevos y partidos), que hoy solo revisó Claude.",
"En Partidos, la pregunta es si el cable nombra a ese partido argentino (no a otro partido o a la palabra en otro sentido).",
"No hace falta conocimiento externo: alcanza con lo que dice el cable."]
for t in txt: ins.append([t])
ins['A1'].font=Font(bold=True,size=13); ins.column_dimensions['A'].width=120
hdr=['n','caso','ref_id','fecha','emisor','asunto','link','extracto','trata_el_tema','nota']
tot=0
for k,name in SHEETS:
    if k=='PART':
        rows=[]
        rnd=random.Random(20261209)
        for p,g in pt.groupby('partido',sort=False):
            if p in ('Recrear','Frepaso / Frente Grande'): continue
            ids=sorted(g.ref_id.unique()); rows+= [(p,i,part[p]['rx']) for i in rnd.sample(ids,min(4,len(ids)))]
    else:
        ids=sorted(ct[ct.caso==k].ref_id.unique()); rnd=random.Random(20261209)
        rows=[(casos[k]['name'],i,casos[k]['rx']) for i in rnd.sample(ids,min(20,len(ids)))]
    ws=wb.create_sheet(name[:31]); ws.append(hdr)
    for n,(c,i,rx) in enumerate(rows,1):
        r=a.loc[i]
        ws.append([n,c,i,r.fecha,r.origin,str(r.subject),f'https://wikileaks.org/plusd/cables/{i}_a.html',extract(i,rx),'',''])
        ws.cell(row=n+1,column=7).hyperlink=f'https://wikileaks.org/plusd/cables/{i}_a.html'
    tot+=len(rows)
    dv=DataValidation(type='list',formula1='"sí,no,parcial"',allow_blank=True); ws.add_data_validation(dv); dv.add(f'I2:I{len(rows)+1}')
    for col,w in zip('ABCDEFGHIJ',[4,22,20,11,22,40,18,90,14,30]): ws.column_dimensions[col].width=w
    for cell in ws[1]: cell.font=Font(bold=True); cell.fill=PatternFill('solid',fgColor='DDE8F5')
    for row in ws.iter_rows(min_row=2):
        for cell in row: cell.alignment=Alignment(wrap_text=True,vertical='top')
    ws.freeze_panes='C2'
    print(name,len(rows))
wb.save('validacion/validacion_filtros_casos_partidos.xlsx'); print('total',tot)
