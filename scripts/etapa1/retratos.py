import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np, spacy
from comun import *
nlp=spacy.load('en_core_web_sm',disable=['ner','lemmatizer'])
d=cargar()
rows=[]
for r in d.itertuples():
    for o in oraciones(limpiar(r.body)):
        if len(o)>600: continue
        f=figuras_en(o,r.anio)
        if len(f)==1: rows.append((r.ref_id,r.anio,r.origin,f[0],o.title() if mayus(o) else o))
S=pd.DataFrame(rows,columns=['ref_id','anio','origin','figura','oracion'])
print('oraciones con una sola figura',len(S)); print(S.figura.value_counts().head(25))
pats={n:p for n,p in FIG_RE}
NO={'former','current','new','other','same','own','last','first','next','national','argentine','presidential','such','many','much','more','most','several','few','previous','late','recent','possible','likely','general','political','public','economic','foreign','federal','provincial','senior','top','key','local','international','vice','second','third','major','full','private','official','u.s.','american','bilateral','own'}
attrs=[]
for (ref,anio,ori,fig,o),doc in zip(S.itertuples(index=False),nlp.pipe(S.oracion.tolist(),batch_size=256)):
    m=pats[fig].search(o)
    if not m: continue
    toks=[t for t in doc if t.idx>=m.start()-1 and t.idx<m.end()]
    if not toks: continue
    head=max(toks,key=lambda t:len(list(t.subtree)))
    while head.head in toks and head.head!=head: head=head.head
    found=set()
    for t in head.children:
        if t.dep_ in('amod','appos'):
            for a in t.subtree:
                if a.pos_=='ADJ': found.add(a.text.lower())
    for a in head.lefts:
        if a.pos_=='ADJ': found.add(a.text.lower())
    if head.dep_ in('nsubj','nsubjpass'):
        v=head.head
        for c in v.children:
            if c.dep_ in('acomp','attr','oprd','xcomp'):
                for a in c.subtree:
                    if a.pos_=='ADJ': found.add(a.text.lower())
    for a in found-NO:
        if re.fullmatch(r"[a-z\-]{3,}",a): attrs.append((ref,anio,ori,fig,a,o))
A=pd.DataFrame(attrs,columns=['ref_id','anio','origin','figura','adjetivo','oracion'])
A.to_csv('salida/retratos_atributos.csv',index=False)
S.groupby(['figura','anio']).size().unstack(fill_value=0).to_csv('salida/retratos_menciones_figura_anio.csv')
print(len(A))
# log-odds con prior informativo (Monroe et al.) por figura vs resto
cnt=A.groupby(['figura','adjetivo']).size().unstack(fill_value=0)
tot=cnt.sum(0); a0=tot*0+0.5+tot/tot.sum()*100
res=[]
for f in cnt.index:
    y=cnt.loc[f]; yr=tot-y
    n1=y.sum(); n2=yr.sum(); A0=a0.sum()
    l=np.log((y+a0)/(n1+A0-y-a0))-np.log((yr+a0)/(n2+A0-yr-a0))
    v=1/(y+a0)+1/(yr+a0); z=l/np.sqrt(v)
    top=z[y>=3].sort_values(ascending=False).head(12)
    for w,zz in top.items(): res.append((f,w,int(y[w]),round(zz,2)))
R=pd.DataFrame(res,columns=['figura','adjetivo','n','z'])
R.to_csv('salida/retratos_adjetivos_distintivos.csv',index=False)
for f,g in R.groupby('figura'):
    print(f, int(cnt.loc[f].sum()), ', '.join(f"{a}({n})" for a,n in zip(g.adjetivo,g.n)))
