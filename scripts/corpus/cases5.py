import pandas as pd,re,json
src=open('tmp/exc.py').read().split('out=[]')[0]; ns={}; exec(src,ns); sentence_case,clean=ns['sentence_case'],ns['clean']
a=pd.read_csv('datos/cables_argentina_2000_2010.csv.gz')
a=a[a.relevancia!='solo_destinatario'].copy()
def content(b):
    b=str(b); m=re.search(r'(?m)^\s*SUBJECT:',b); return b[m.end():] if m else b
a['C']=a.body.map(content)
a['P']=a.C.map(lambda c:[x for x in re.split(r'\n\s*\n|(?=¶\d)',c) if x.strip()])
a['PU']=a.P.map(lambda ps:[re.sub(r'\s+',' ',x.upper()) for x in ps])
AR=re.compile(r'ARGEN-?\s*TIN|BUENOS\s+AIRES|\bGOA\b|KIRCHNER')
SU=a.subject.fillna('').str.upper(); BA=a.origin.str.contains('Buenos Aires',na=False)
def cl(s):
    s=str(s).upper()
    return 'Secreto//NOFORN' if 'SECRET' in s and 'NOFORN' in s else 'Secreto' if 'SECRET' in s else 'Confidencial//NOFORN' if 'CONFIDENTIAL' in s and 'NOFORN' in s else 'Confidencial' if 'CONFIDENTIAL' in s else 'No clasificado (uso oficial)' if 'OFFICIAL USE' in s else 'No clasificado'
T=json.load(open('tmp/T.json'))
CASES=[('amia','AMIA',r'\bAMIA\b|JEWISH COMMUNITY CENT|NISMAN|ISRAELI EMBASSY BOMBING','any'),
('malvinas','Malvinas',r'FALKLAND|MALVINAS|SOUTH ATLANTIC ISLANDS','any'),
('antartida','Antártida',T['antartida'],'co'),
('ipr','Falsificación y La Salada',r'LA SALADA|COUNTERFEIT|\bPIRAC(?:Y|IES)\b|\bPIRATED\b|SPECIAL 301|NOTORIOUS MARKET|INTELLECTUAL PROPERTY','ba'),
('antonini','Valija de Antonini Wilson',T['antonini'],'co'),
('energia','Energía y gas',T['energia'],'co'),
('nuclear','Nuclear',T['nuclear'],'co'),
('deuda','Deuda, FMI y holdouts',T['deuda'],'co'),
('campo','Conflicto del campo',T['campo'],'co'),
('papeleras','Papeleras con Uruguay',T['papeleras'],'co'),
('triple','Triple Frontera y terrorismo',T['triple'],'co'),
('narco','Narcotráfico y efedrina',T['narco'],'co'),
('ddhh','Juicios de derechos humanos',T['ddhh'],'co')]
def excerpt(ps,p):
    rx=re.compile(p)
    hits=[clean(x) for x in ps if rx.search(re.sub(r'\s+',' ',x.upper()))]
    hits=[h for h in hits if len(h)>20]
    if not hits: return ''
    h=max(hits[:4],key=lambda x:len(rx.findall(x.upper()))+(2 if AR.search(x.upper()) else 0))
    if len(h)>800:
        i=rx.search(h.upper()).start(); st=h.rfind('. ',0,max(0,i-250)); st=0 if st<0 else st+2
        en=h.find('. ',i+350); en=len(h) if en<0 else en+1
        h=('… ' if st>0 else '')+h[st:en]+(' …' if en<len(h) else '')
    return sentence_case(h)
casos=[];ids=[]
for k,name,p,rule in CASES:
    rx=re.compile(p)
    hits=a.PU.map(lambda ps:sum(len(rx.findall(x)) for x in ps))
    co=a.PU.map(lambda ps:sum(1 for x in ps if rx.search(x) and AR.search(x)))
    subj=SU.map(lambda s:bool(rx.search(s)))
    inc=hits>0
    if rule=='co': inc&=(BA|(co>0)|subj)
    if rule=='ba': inc&=BA
    s=a[inc].copy(); s['hits']=hits[inc]; s['subj']=subj[inc]; s['foco']=(s.hits>=3)|s.subj
    s['sal']=s.C.str.upper().str.contains('LA SALADA') if k=='ipr' else False
    key=s.sort_values(['sal','subj','hits'],ascending=False).head(15).sort_values('created')
    cls=s.classification.map(cl).value_counts().to_dict()
    casos.append({'k':k,'name':name,'n':int(len(s)),'foco':int(s.foco.sum()),'ba':int(s.origin.str.contains('Buenos Aires',na=False).sum()),'sal':int(s.sal.sum()) if k=='ipr' else 0,
      'yrs':{int(y):{'foco':int(((s.anio==y)&s.foco).sum()),'mencion':int(((s.anio==y)&~s.foco).sum())} for y in range(2000,2011)},
      'orig':[[o.replace('Embassy ','Emb. '),int(v)] for o,v in s.origin.value_counts().head(8).items()],'cls':cls,
      'key':[{'id':r.ref_id,'f':r.fecha,'o':r.origin,'s':sentence_case(str(r.subject)) if r.subject==r.subject else '(sin asunto)','c':cl(r.classification),'n':int(r.hits),'ex':excerpt(r.P,p)} for r in key.itertuples()],
      'rx':p})
    ids+= [(k,i) for i in s.ref_id]
    sec=(cls.get('Secreto',0)+cls.get('Secreto//NOFORN',0))/max(1,len(s))*100
    pk=max(casos[-1]['yrs'].items(),key=lambda x:x[1]['foco']+x[1]['mencion'])[0]
    print(f"{name:32} n={len(s):4} foco={int(s.foco.sum()):4} BA={casos[-1]['ba']:4} sec={sec:4.1f}% pico={pk}")
pd.DataFrame(ids,columns=['caso','ref_id']).to_csv('datos/casos_tematicos.csv',index=False)
json.dump(casos,open('tmp/casos.json','w'),ensure_ascii=False,allow_nan=False)
for c in casos[4:6]:
    for r in c['key'][:2]: print(c['k'],r['f'],r['s'][:70],'|',r['ex'][:160])
