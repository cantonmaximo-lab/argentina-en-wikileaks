import pandas as pd,re,json,collections
P='datos/'
a=pd.read_csv(P+'cables_argentina_2000_2010.csv'); m=pd.read_csv(P+'metadatos_todos_2000_2010.csv')
a['ym']=a.fecha.str[:7]; m['anio']=m.created.str[:4].astype(int)
out={}
# 1 timeline monthly by relevancia
t=a.groupby(['ym','relevancia']).size().unstack(fill_value=0)
out['mensual']=[{'m':i,**{k:int(v) for k,v in r.items()}} for i,r in t.iterrows()]
tot=m.groupby('anio').size(); ay=a[a.relevancia!='solo_destinatario'].groupby('anio').size(); cy=a[a.relevancia=='central'].groupby('anio').size()
out['anual']=[{'y':int(y),'total':int(tot[y]),'arg':int(ay.get(y,0)),'central':int(cy.get(y,0)),'ba':int(((a.anio==y)&a.criterios.str.contains('origen_BA')).sum())} for y in tot.index]
# clas normalization
def cl(c):
    c=str(c).upper()
    if 'SECRET' in c and 'NOFORN' in c: return 'Secreto//NOFORN'
    if 'SECRET' in c: return 'Secreto'
    if 'CONFIDENTIAL' in c and 'NOFORN' in c: return 'Confidencial//NOFORN'
    if 'CONFIDENTIAL' in c: return 'Confidencial'
    if 'OFFICIAL USE' in c: return 'No clasificado (uso oficial)'
    return 'No clasificado'
a['cl']=a.classification.map(cl)
# 2 interlocutores
sub=a[a.relevancia!='solo_destinatario']
orig=sub.origin.value_counts()
out['origenes']=[{'o':k,'n':int(v)} for k,v in orig.head(20).items()]
def norm(x):
    X=x.upper()
    for k,v in [('SECSTATE','Washington (SecState)'),('NSC','NSC'),('NATIONAL SECURITY COUNCIL','NSC'),('USSOCOM','USSOCOM'),('USDOC','Comercio EE.UU.'),('DEPT OF COMMERCE','Comercio EE.UU.'),('USCOMSOLANT','USCOMSOLANT'),('MERCOSUR COLLECTIVE','Colectivo Mercosur'),('SECDEF','SecDef'),('CIA','CIA'),('DIA ','DIA'),('TREAS','Tesoro EE.UU.'),('SOUTHCOM','SOUTHCOM'),('USCINCSO','SOUTHCOM'),('JOINT STAFF','Joint Staff'),('USUN','USUN Nueva York'),('DEA','DEA'),('FBI','FBI')]:
        if k in X+' ': return v
    x=re.sub(r'^\w*/','',x.strip()); x=re.sub(r'^(AMEMBASSY|AMCONSUL|USMISSION|USDEL|AMEMB)\s+','',x); return x.strip().title()
edges=collections.Counter()
for o,h in zip(sub.origin,sub.header_to.fillna('')):
    for part in h.split(' | '):
        for d in re.split(r'\s{2,}|,',re.sub(r'^(TO|INFO)\s+','',part)):
            d=re.sub(r'\b(IMMEDIATE|PRIORITY|ROUTINE|FLASH|NIACT)\b.*$','',d); d=re.sub(r'\s+\d+$','',d).strip()
            if 2<len(d)<50: edges[(norm(o.replace('Embassy ','').replace('Consulate ','').replace('Secretary of State','SECSTATE')),norm(d))]+=1
for k in list(edges):
    if k[1] in ('Secstate Washdc','Secstate Wash Dc','Secstate Washingtondc'): edges[(k[0],'Washington (SecState)')]+=edges.pop(k)
out['aristas']=[{'s':s,'t':t,'n':n} for (s,t),n in edges.most_common(150) if s!=t]
out['ba_dest']=collections.Counter(t for (s_,t),n in edges.items() for _ in range(n) if s_=='Buenos Aires').most_common(15)
ba=sub[sub.origin.str.contains('Buenos Aires',na=False)]
# 3 crisis desde afuera 2000-2004
cr=a[(a.anio<=2004)&(a.menciones_texto>0)].copy()
def exc(b):
    b=str(b); mm=re.search(r'(?m)^\s*SUBJECT:',b); c=b[mm.start():] if mm else b
    i=re.search(r'(?i)argen-?\s*tin|buenos\s+aires',c)
    if not i: return ''
    s=re.sub(r'\s+',' ',c[max(0,i.start()-220):i.end()+260]); return '…'+s+'…'
cr['ex']=cr.body.map(exc)
out['crisis']=[{'id':r.ref_id,'f':r.fecha,'o':r.origin,'s':r.subject,'c':cl(r.classification),'n':int(r.menciones_texto),'r':r.relevancia,'ex':r.ex} for r in cr.itertuples()]
# 4 retratos: cables per year mentioning person (text part)
P_={'De la Rúa':r'DE LA RUA','Cavallo':r'CAVALLO','Duhalde':r'DUHALDE','Lavagna':r'LAVAGNA','Menem':r'\bMENEM\b','Néstor Kirchner':r'N[EÉ]STOR KIRCHNER|PRESIDENT KIRCHNER(?! FERNANDEZ)|\bNK\b','Cristina F. de Kirchner':r'CRISTINA|FERNANDEZ DE KIRCHNER|\bCFK\b','Cobos':r'\bCOBOS\b','Macri':r'\bMACRI\b','Scioli':r'\bSCIOLI\b','Guillermo Moreno':r'GUILLERMO MORENO|\bMORENO\b(?=.{0,200}(INDEC|PRICE|COMMERCE))','Taiana':r'\bTAIANA\b','Bielsa':r'\bBIELSA\b','Chávez (en cables AR)':r'\bCHAVEZ\b'}
txt=a.body.fillna('').str.upper().str.replace(r'ASCANIO\s+CAVALLO|GABRIEL\s+CAVALLO|JUDGE\s+CAVALLO|EDUARDO\s+LUIS\s+DUHALDE|LUIS\s+DUHALDE|E\.\s*L\.\s*DUHALDE','',regex=True)
txt=txt.where(a.relevancia!='solo_destinatario','')
txt=txt.where(a.ref_id!='08BUENOSAIRES663',txt.str.replace('CAVALLO','',regex=False))  # Gabriel Cavallo (socio de Lanata)
ret=[]
for name,p in P_.items():
    hit=txt.str.contains(p,regex=True)
    g=a[hit].groupby('anio').size()
    ret.append({'p':name,'v':{int(y):int(g.get(y,0)) for y in range(2000,2011)},'tot':int(hit.sum()),'secret':round(float((a[hit].cl.str.startswith('Secreto')).mean()*100),1) if hit.sum() else 0})
out['retratos']=ret
# 5 secreto por tema
tags=collections.Counter(t for ts in sub.tags.fillna('') for t in set(ts.split()) if re.fullmatch(r'[A-Z]{4}',t))
TAGN={'PREL':'Relaciones exteriores','PGOV':'Política interna','ECON':'Economía','EFIN':'Finanzas','ETRD':'Comercio','PINR':'Inteligencia / perfiles','SNAR':'Narcotráfico','PTER':'Terrorismo','KCRM':'Crimen','PHUM':'Derechos humanos','MARR':'Asuntos militares','KPAO':'Prensa y diplomacia pública','EINV':'Inversiones','ENRG':'Energía','EAGR':'Agricultura','OVIP':'Visitas oficiales','KJUS':'Justicia','ASEC':'Seguridad','PINS':'Seguridad nacional','SOCI':'Sociedad','KDEM':'Democracia','CVIS':'Visas','EAID':'Ayuda','MASS':'Asistencia militar','KNNP':'No proliferación','ELAB':'Trabajo','KTFN':'Financiamiento terrorismo','EPET':'Petróleo','SENV':'Ambiente','TRGY':'Energía nuclear','KMDR':'Reacción de medios','OPRC':'Prensa y opinión pública'}
sec=[]
for tg,n in tags.most_common(18):
    s=sub[sub.tags.fillna('').str.split().map(lambda l:tg in l)]
    vc=s.cl.value_counts()
    sec.append({'tag':tg,'name':TAGN.get(tg,tg),'n':int(n),'d':{k:int(v) for k,v in vc.items()}})
out['secreto']=sec
out['totales']={'cables':int(len(a)),'sin_solo_dest':int(len(sub)),'central':int((a.relevancia=='central').sum()),'ba':int(a.criterios.str.contains('origen_BA').sum()),'todos':int(len(m))}
out['clasif_total']=sub.cl.value_counts().to_dict()
import math
def cln(x):
    if isinstance(x,float) and math.isnan(x): return None
    if isinstance(x,dict): return {k:cln(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)): return [cln(v) for v in x]
    return x
json.dump(cln(out),open('tmp/agg.json','w'),ensure_ascii=False,allow_nan=False)
print(out['ba_dest']);print(out['totales'],out['clasif_total']); print(out['origenes'][:12]); print(out['aristas'][:15]); print([(r['p'],r['tot']) for r in ret]); print([(s['tag'],s['n']) for s in sec]); print(len(out['crisis']))
