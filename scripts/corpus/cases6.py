import pandas as pd,re,json,sys
sys.path.insert(0,'tmp')
src=open('tmp/exc.py').read().split('out=[]')[0]; ns={}; exec(src,ns); sentence_case,clean=ns['sentence_case'],ns['clean']
import nc3
a=nc3.a
a['P']=a.C.map(lambda c:[x for x in re.split(r'\n\s*\n|(?=¶\d)',c) if x.strip()])
c5=open('tmp/cases5.py').read()
for fn in ['def cl(','def excerpt(']:
    i=c5.index(fn); j=c5.index('\n',c5.index('return',c5.index('return',i)+1 if fn=='def excerpt(' else i))
exec(c5[c5.index('def cl('):c5.index('casos=[];ids=[]')].replace("T=json.load(open('tmp/T.json'))",'').split('CASES=[')[0]+c5[c5.index('def excerpt('):c5.index('casos=[];ids=[]')],globals())
AR=nc3.AR
NEW=[('venezuela','Venezuela y Chávez'),('cumbre','Cumbre de Mar del Plata (2005) y ALCA'),('china','China'),('rusia','Rusia'),('soja','Soja y precios de commodities')]
casos=json.load(open('tmp/casos.json')); casos=[c for c in casos if c['k'] not in dict(NEW)]
ids=pd.read_csv('datos/casos_tematicos.csv'); ids=ids[~ids.caso.isin(dict(NEW))]
new_ids=[]
for k,name in NEW:
    lst,hits,subj,hc=nc3.run(k)
    p=nc3.T[k]
    s=a[a.ref_id.isin(lst)].copy(); s['hits']=hits.values; s['subj']=subj.values; s['foco']=(s.hits>=3)|s.subj
    def ex(r):
        ss=hc[r.Index][1]
        if ss:
            # find the original-case paragraph containing first qualifying sentence
            t=ss[0]; 
            for x in r.P:
                if t[:60] in re.sub(r'\s+',' ',x.upper()):
                    e=excerpt([x],p) or ''
                    if e and e.lower().strip(' .')!=str(r.subject).lower().strip(' .'): return e
        cand=[x for x in r.P if re.search(p,re.sub(r'\s+',' ',x.upper())) and re.sub(r'\s+',' ',x.upper()).strip(' .')!=str(r.subject).upper().strip(' .')]
        return excerpt(cand,p) if cand else excerpt(r.P,p)
    s['arsu']=s.subject.fillna('').str.upper().str.contains('ARGENTIN')|s.origin.str.contains('Buenos Aires',na=False)
    key=s.sort_values(['arsu','subj','hits'],ascending=False).head(15).sort_values('created')
    cls=s.classification.map(cl).value_counts().to_dict()
    casos.append({'k':k,'name':name,'n':int(len(s)),'foco':int(s.foco.sum()),'ba':int(s.origin.str.contains('Buenos Aires',na=False).sum()),'sal':0,
      'yrs':{int(y):{'foco':int(((s.anio==y)&s.foco).sum()),'mencion':int(((s.anio==y)&~s.foco).sum())} for y in range(2000,2011)},
      'orig':[[o.replace('Embassy ','Emb. '),int(v)] for o,v in s.origin.value_counts().head(8).items()],'cls':cls,
      'key':[{'id':r.ref_id,'f':r.fecha,'o':r.origin,'s':sentence_case(str(r.subject)) if r.subject==r.subject else '(sin asunto)','c':cl(r.classification),'n':int(r.hits),'ex':ex(r)} for r in key.itertuples()],
      'rx':p.replace('(?<!PEDRO )','')})
    new_ids+=[(k,i) for i in s.ref_id]
    sec=(cls.get('Secreto',0)+cls.get('Secreto//NOFORN',0))/max(1,len(s))*100
    print(f"{name:40} n={len(s)} foco={int(s.foco.sum())} BA={casos[-1]['ba']} sec={sec:.1f}% sinEx={sum(1 for r in casos[-1]['key'] if not r['ex'])}")
pd.concat([ids,pd.DataFrame(new_ids,columns=['caso','ref_id'])]).to_csv('datos/casos_tematicos.csv',index=False)
json.dump(casos,open('tmp/casos.json','w'),ensure_ascii=False,allow_nan=False)
for c in casos[-5:]:
    for r in c['key'][:3]: print(c['k'],r['id'],r['s'][:60],'|',r['ex'][:200])
