import pandas as pd, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from statsmodels.stats.proportion import proportion_confint as ci
M=pd.read_csv('out/retratos_muestra_v2.csv')
C=pd.read_csv('codif2/codigos_v2.txt',sep=':',header=None,names=['cid','ok','tono','rasgos','voz'],dtype=str,keep_default_na=False)
C['cid']=C.cid.astype(int); D=M.merge(C,on='cid'); D['ok']=D.ok.astype(int)
D.to_csv('out/retratos_codificacion_v2.csv',index=False)
U=pd.read_csv('out/retratos_universo_v2.csv').figura.value_counts()
V=D[D.ok==1].copy()
print('mal atribuidas',(D.ok==0).sum(),'de',len(D))
R=[]
for f,g in V.groupby('figura'):
    n=len(g); row=dict(figura=f,n=n,universo=U[f])
    for t,lab in [('-','neg'),('+','pos'),('0','neu')]:
        k=(g.tono==t).sum(); lo,hi=ci(k,n,method='wilson'); row[lab]=k/n; row[lab+'_lo']=lo; row[lab+'_hi']=hi
    for r in 'CPKIDWUNAHOR': row['r_'+r]=g.rasgos.str.contains(r).mean()
    for v in 'ETF': row['voz_'+v]=(g.voz==v).mean()
    R.append(row)
R=pd.DataFrame(R).sort_values('neg',ascending=False); R.to_csv('out/retratos_v2_resumen.csv',index=False)
pd.set_option('display.width',250); print(R[['figura','n','neg','neg_lo','neg_hi','pos','neu','voz_E','voz_T','voz_F']].round(2).to_string())
# total ponderado por universo
w=V.figura.map(U/U.sum())/V.figura.map(V.figura.value_counts()/len(V))
for t in '-+0': print('ponderado',t,round(np.average(V.tono==t,weights=w),3))
# tono por voz
X=pd.crosstab(V.voz,V.tono,normalize='index').round(3); print(X); print(pd.crosstab(V.voz,V.tono))
print('evaluativas (tono != 0):',(V.tono!='0').mean().round(3))
# v1 vs v2
v1=pd.read_csv('out/retratos_codificacion_llm.csv') if __import__('os').path.exists('out/retratos_codificacion_llm.csv') else None
if v1 is not None and 'tono' in v1: print('v1 neg',(v1.tono=='-').mean().round(3),'pos',(v1.tono=='+').mean().round(3))
# figura
fig,ax=plt.subplots(1,2,figsize=(12,5.6),sharey=True,gridspec_kw=dict(width_ratios=[3,2]))
y=np.arange(len(R)); lab=[f"{a} (n={b})" for a,b in zip(R.figura,R.n)]
ax[0].barh(y,R.neg,color='#c0504d',label='desfavorable'); ax[0].barh(y,R.neu,left=R.neg,color='#d9d9d9',label='neutra o descriptiva'); ax[0].barh(y,R.pos,left=R.neg+R.neu,color='#4f81bd',label='favorable')
ax[0].errorbar(R.neg,y,xerr=[R.neg-R.neg_lo,R.neg_hi-R.neg],fmt='none',ecolor='k',capsize=2,lw=.8)
ax[0].set_yticks(y,lab); ax[0].invert_yaxis(); ax[0].set_xlim(0,1); ax[0].legend(loc='upper center',bbox_to_anchor=(.5,-.12),ncol=3,fontsize=8,frameon=False)
ax[0].set_title('Tono hacia la figura (barra negra: IC 95% de "desfavorable")',fontsize=10)
vv=R[['voz_E','voz_T','voz_F']].values; l=np.zeros(len(R))
for k,(c,n) in enumerate(zip(['#7f7f7f','#f79646','#9bbb59'],['embajada','terceros citados','la propia figura'])):
    ax[1].barh(y,vv[:,k],left=l,color=c,label=n); l+=vv[:,k]
ax[1].set_xlim(0,1); ax[1].set_title('Quién habla en la oración',fontsize=10); ax[1].legend(loc='upper center',bbox_to_anchor=(.5,-.12),ncol=3,fontsize=8,frameon=False)
fig.suptitle('Retratos en los cables, muestra aleatoria estratificada (35 oraciones sorteadas por figura, semilla 20261209; n = oraciones bien atribuidas)',fontsize=11)
fig.text(.01,.01,'Fuente: Cablegate, cables sobre Argentina 2000-2010, sin copias regionales ni resúmenes de prensa. Codificación: Claude; acuerdo con codificador humano pendiente.',fontsize=7.5)
plt.tight_layout(rect=(0,.05,1,.95)); plt.savefig('out/retratos_v2_tono_voz.png',dpi=160)
