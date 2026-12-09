import pandas as pd, numpy as np, re, sys
D='datos/'; O='salida/'
d=pd.read_csv(D+'cables_argentina_2000_2010_metadatos.csv')
m=pd.read_csv(D+'metadatos_todos_2000_2010.csv')
for x in (d,m):
    x['anio']=pd.to_datetime(x['created'],errors='coerce').dt.year
    x['restringido']=x.classification.str.contains('SECRET|CONFIDENTIAL')
    x['tagset']=x.tags.fillna('').apply(lambda s: sorted({t for t in s.split() if re.fullmatch(r'[A-Z]{4}',t)}))
c=d[(d.relevancia!='solo_destinatario')&~d.subject.fillna('').str.upper().str.contains('CLEARANCE')].copy()
print('corpus de contenido',len(c))
# ---- secreto por tema
def tagtab(x):
    e=x[['ref_id','restringido','tagset']].explode('tagset').dropna()
    return e.groupby('tagset').restringido.agg(['size','mean'])
ta=tagtab(c).rename(columns={'size':'n_arg','mean':'restr_arg'})
tg=tagtab(m).rename(columns={'size':'n_global','mean':'restr_global'})
t=ta.join(tg); t=t[t.n_arg>=40]
t['dif_pp']=(t.restr_arg-t.restr_global)*100
t=t.sort_values('restr_arg',ascending=False)
t.round(3).to_csv(O+'secreto_por_tag.csv')
print(t.round(2).to_string())
print('restringido arg',c.restringido.mean(),'global',m.restringido.mean())
# por origen
c['grupo']=np.where(c.origin=='Embassy Buenos Aires','Buenos Aires','Otras')
print(c.groupby(['grupo']).restringido.mean())
# ---- desde afuera
f=c[c.origin!='Embassy Buenos Aires']
tot=m.groupby(['origin','anio']).size().rename('total_origen')
oy=f.groupby(['origin','anio']).size().rename('n_arg').to_frame().join(tot)
oy['pct']=oy.n_arg/oy.total_origen*100
oy.to_csv(O+'afuera_origen_anio.csv')
top=f.origin.value_counts().head(20)
piv=f[f.origin.isin(top.index)].pivot_table(index='origin',columns='anio',values='ref_id',aggfunc='size',fill_value=0).loc[top.index]
print(piv.to_string())
pc=oy.reset_index()
pc=pc[pc.origin.isin(top.index)].pivot_table(index='origin',columns='anio',values='pct').loc[top.index].round(1)
print(pc.to_string())
early=c[c.anio<=2004].sort_values('created')[['ref_id','created','origin','classification','relevancia','subject']]
early.to_csv(O+'cables_2000_2004_contenido.csv',index=False)
print(early.groupby([early.anio if 'anio' in early else early.created.str[:4],'origin']).size().to_string() if False else early.assign(a=early.created.str[:4]).groupby(['a','origin']).size().to_string())
