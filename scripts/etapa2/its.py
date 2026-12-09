import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np, statsmodels.formula.api as smf, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from comun import *
exec(open('scripts/agenda.py').read().split("rows=[]")[0].split("TEMAS={")[0])  # imports only
src=open('scripts/agenda.py').read()
TEMAS=eval(src[src.index("TEMAS={")+6:src.index("}\nrows")+1])
d=cargar(); d=d[d.origin=='Embassy Buenos Aires']; d['mes']=pd.to_datetime(d.created).dt.to_period('M')
rows=[]
for r in d.itertuples():
    ps=[p for p in re.split(r'¶\s*\d+',limpiar(r.body)) if len(p)>80] or [limpiar(r.body)]
    for p in ps:
        lp=p.lower(); row={'mes':r.mes}
        for k,v in TEMAS.items(): row[k]=bool(re.search(v,lp))
        rows.append(row)
P=pd.DataFrame(rows); P=P[(P.mes>=pd.Period('2005-07','M'))&(P.mes<=pd.Period('2010-02','M'))]
M=P.groupby('mes')[list(TEMAS)].mean()*100; M['n_parrafos']=P.groupby('mes').size()
M.to_csv('salida/e2_temas_mensual_embajada.csv')
EV=[('Intervención del INDEC','2007-01','Inflación e INDEC'),('Valija de Antonini Wilson','2007-08','Valija de Antonini Wilson'),
    ('Elecciones presidenciales','2007-10','Elecciones y partidos'),('Resolución 125 (campo)','2008-03','Conflicto del campo'),
    ('Voto de Cobos','2008-07','Conflicto del campo'),('Estatización de las AFJP','2008-10','Deuda, FMI y holdouts'),
    ('Elecciones legislativas','2009-06','Elecciones y partidos'),('Ley de medios','2009-08','Medios y Clarín')]
res=[]
for nombre,m0,tema in EV:
    e=pd.Period(m0,'M'); w=M.loc[e-12:e+12,[tema]].copy(); w.columns=['y']
    w['t']=np.arange(len(w)); w['post']=(w.index>=e).astype(int); w['tp']=w.t*w.post
    f=smf.ols('y~t+post+tp',data=w).fit(cov_type='HAC',cov_kwds={'maxlags':2})
    pre=w[w.post==0].y.mean(); post=w[w.post==1].y.iloc[:3].mean()
    res.append((nombre,m0,tema,round(pre,1),round(post,1),round(f.params['post'],1),round(f.conf_int().loc['post',0],1),round(f.conf_int().loc['post',1],1),round(f.pvalues['post'],3)))
R=pd.DataFrame(res,columns=['evento','mes','tema','% previo (12 meses)','% en los 3 meses siguientes','salto de nivel (pp)','IC95 inf','IC95 sup','p'])
R.to_csv('salida/e2_series_interrumpidas.csv',index=False); pd.set_option('display.width',250); print(R.to_string())
fig,axs=plt.subplots(4,2,figsize=(12,12),sharex=True)
for ax,(nombre,m0,tema) in zip(axs.flat,EV):
    s=M[tema]; x=s.index.to_timestamp()
    ax.plot(x,s.values,color='#4a6fa5',lw=1.2); ax.axvline(pd.Period(m0,'M').to_timestamp(),color='#c0504d',ls='--',lw=1)
    ax.set_title(f"{nombre} ({m0})\n% de párrafos sobre: {tema}",loc='left',fontsize=9); ax.spines[['top','right']].set_visible(False); ax.tick_params(labelsize=8)
fig.suptitle('Series interrumpidas: temas en los cables de la embajada en Buenos Aires, por mes (2005-2010)',x=0.01,ha='left',fontsize=12)
plt.tight_layout(rect=[0,0,1,0.96]); plt.savefig('salida/figuras/e2_series_interrumpidas.png',dpi=170)
