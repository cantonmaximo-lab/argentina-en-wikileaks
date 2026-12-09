import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np
from comun import *
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
V=SentimentIntensityAnalyzer()
O='salida/e2_'
d=cargar(); d=d[d.origin=='Embassy Buenos Aires']; d['mes']=pd.to_datetime(d.created).dt.to_period('M')
HEDGE=r"\b(likely|unlikely|may|might|could|probably|possibly|appears?|seems?|perhaps|suggests?)\b"
WE=r"\b(we (believe|think|assess|expect|suspect|doubt|judge|see|note)|in our view|our (view|assessment|sense))\b"
GOA=r"\b(goa|gob|government|kirchner|cfk|casa rosada|administration)\b"
def partes(b):
    t=limpiar(b)
    com=[]
    for m in re.finditer(r"(?:^|[\s.(])(?:begin )?comment\s*[:.\-]+(.*?)(?:end comment|$)",t,re.I|re.S):
        seg=m.group(1)
        if len(seg)>40: com.append(seg[:6000])
    c=' '.join(com); h=t
    for s in com: h=h.replace(s,' ')
    return h,c
rows=[]
for r in d.itertuples():
    h,c=partes(r.body)
    for kind,txt in (('hechos',h),('comentario',c)):
        if len(txt)<60: continue
        words=len(txt.split())
        sents=oraciones(txt)
        sc=[V.polarity_scores(s)['compound'] for s in sents if re.search(GOA,s,re.I)]
        rows.append(dict(ref_id=r.ref_id,mes=r.mes,anio=r.anio,parte=kind,palabras=words,
            hedges_1000=len(re.findall(HEDGE,txt,re.I))/words*1000,
            nosotros_1000=len(re.findall(WE,txt,re.I))/words*1000,
            tono_gob=np.mean(sc) if sc else np.nan, neg_gob=np.mean([x<-0.05 for x in sc]) if sc else np.nan))
X=pd.DataFrame(rows); X.to_csv(O+'hechos_comentario.csv',index=False)
n=d.ref_id.nunique(); nc=X[X.parte=='comentario'].ref_id.nunique()
print('cables',n,'con comentario',nc,round(nc/n*100,1))
S=X.groupby('parte')[['palabras','hedges_1000','nosotros_1000','tono_gob','neg_gob']].mean().round(3); print(S)
# pareado: solo cables con ambas partes
both=X.pivot_table(index='ref_id',columns='parte',values=['hedges_1000','tono_gob','neg_gob'])
both=both.dropna()
print('pares',len(both)); print(both.mean().round(3))
from scipy import stats
for v in ['hedges_1000','tono_gob','neg_gob']:
    print(v, stats.wilcoxon(both[(v,'comentario')],both[(v,'hechos')]).pvalue)
Y=X[X.parte=='comentario'].groupby('anio')[['tono_gob','neg_gob','hedges_1000']].mean().round(3); Y['n']=X[X.parte=='comentario'].groupby('anio').size(); print(Y)
Y.to_csv(O+'comentario_por_anio.csv')
