import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np
from comun import *
O='salida/e2_'
d=pd.read_csv(D+'cables_argentina_2000_2010.csv'); d['fecha_dt']=pd.to_datetime(d.created,errors='coerce')
d=d[(d.origin=='Embassy Buenos Aires')]
t=d.tags.fillna('')+' '+d.subject.fillna('')
d['prensa']=t.str.contains(r'\bKMDR\b|\bOPRC\b|MEDIA REACTION',regex=True)
d=d[~d.subject.fillna('').str.upper().str.contains('CLEARANCE')]
TEMAS={
 'Elecciones y partidos':r"\belection|\bcampaign|\bcandida|\bballot|\bprimar(y|ies)\b|\bpolls?\b",
 'Conflicto del campo':r"\bfarm(ers?|ing)? (strike|protest|conflict|sector|groups?|leaders?)|\bexport (tax|taxes|duties|retention)|\bretenciones|resolution 125|\brural (sector|society)|\bagricultural (sector|producers|strike)",
 'Inflación e INDEC':r"\binflation|\bindec\b|price controls?|consumer price",
 'Deuda, FMI y holdouts':r"\bimf\b|\bholdouts?|paris club|\bdebt (swap|restructuring|exchange)|\bdefault|\bbondholders",
 'Energía':r"\benergy (crisis|shortage|supply)|\bnatural gas|\belectricity|\bblackouts?|\bfuel shortage|\bypf\b|\benarsa",
 'Irán y AMIA':r"\bamia\b|\biran(ian)?\b|\bnisman",
 'Venezuela y Chávez':r"\bchavez|\bvenezuela",
 'Malvinas':r"\bfalklands?|\bmalvinas",
 'Papeleras con Uruguay':r"\bpulp mill|\bpaper mill|\bbotnia|\bgualeguaychu|\bfray bentos",
 'Narcotráfico y efedrina':r"\bdrug traffick|\bnarcotic|\bephedrine|\bcocaine",
 'Derechos humanos y juicios':r"\bhuman rights trials?|\bdirty war|\bdisappeared|\bjulio lopez|\bmilitary dictatorship|\bobediencia|\bpunto final|\b1976-83",
 'Valija de Antonini Wilson':r"\bantonini|\bsuitcase|\bvalija",
 'Relación con EE.UU.':r"\bbilateral relation|\bu\.?s\.?-argentin|\banti-americanism|\banti-u\.?s\.?\b",
 'Inseguridad y delito':r"\bcrime\b|\bcrime rate|\binsecurity|\bkidnapp|\bblumberg",
 'Medios y Clarín':r"\bclarin group|\bmedia law|\baudiovisual|\bpapel prensa|\bfreedom of the press|\bpress freedom",
}
rows=[]
for r in d.itertuples():
    if pd.isna(r.fecha_dt): continue
    ps=[p for p in re.split(r'¶\s*\d+|\n\s*\d+\.\s',limpiar(r.body)) if len(p)>80] or [limpiar(r.body)]
    m=r.fecha_dt.to_period('M')
    for p in ps:
        lp=p.lower()
        row={'ref_id':r.ref_id,'mes':m,'prensa':r.prensa}
        for k,v in TEMAS.items(): row[k]=bool(re.search(v,lp))
        rows.append(row)
P=pd.DataFrame(rows)
P=P[(P.mes>=pd.Period('2006-01','M'))&(P.mes<=pd.Period('2007-12','M'))]
nc=P[P.prensa].groupby('mes').ref_id.nunique(); P=P[P.mes.isin(nc[nc>=5].index)]
G=P.groupby(['prensa','mes'])[list(TEMAS)].mean()*100
emb=G.loc[False]; pre=G.loc[True]
idx=emb.index.intersection(pre.index); emb=emb.loc[idx]; pre=pre.loc[idx]
emb.to_csv(O+'agenda_embajada_mensual.csv'); pre.to_csv(O+'agenda_prensa_mensual.csv')
print('meses',len(idx),'parrafos embajada',(~P.prensa).sum(),'prensa',P.prensa.sum())
res=[]
for k in TEMAS:
    a=emb[k]; b=pre[k]
    cc={L: a.corr(b.shift(L)) for L in range(-2,3)}   # L>0: prensa adelantada L meses
    best=max(cc,key=lambda L: -9 if pd.isna(cc[L]) else cc[L])
    res.append((k,round(a.mean(),2),round(b.mean(),2),round(cc[0],2),best,round(cc[best],2)))
R=pd.DataFrame(res,columns=['tema','% párrafos embajada','% párrafos prensa','correlación mismo mes','desfase óptimo (meses, + = prensa primero)','correlación en desfase óptimo'])
R.to_csv(O+'agenda_comparacion.csv',index=False); pd.set_option('display.width',250); print(R.to_string())
