"""Acuerdo Claude vs Max en las 80 oraciones: uso: python kappa_retratos_v2.py planilla_Max.xlsx"""
import sys, pandas as pd
from sklearn.metrics import cohen_kappa_score as k
X=pd.read_excel(sys.argv[1],sheet_name='oraciones'); X.columns=['cid','figura','anio','origin','ref_id','oracion','ok','tono','rasgos','voz','nota']
C=pd.read_csv('datos/etapa1/retratos_codificacion_v2.csv',dtype=str,keep_default_na=False); C['cid']=C.cid.astype(int)
D=X.merge(C[['cid','ok','tono','rasgos','voz']],on='cid',suffixes=('_max','_cl'))
for c in ['ok','tono','voz']:
    a=D[c+'_max'].astype(str).str.strip().str.upper(); b=D[c+'_cl'].astype(str).str.upper(); m=(a!='')&(a!='NAN')
    print(c,'n',m.sum(),'acuerdo',round((a[m]==b[m]).mean(),3),'kappa',round(k(a[m],b[m]),3))
for r in 'CPKIDWUNAHOR':
    a=D.rasgos_max.fillna('').astype(str).str.upper().str.contains(r); b=D.rasgos_cl.str.contains(r)
    if a.sum()+b.sum(): print('rasgo',r,'max',a.sum(),'claude',b.sum(),'kappa',round(k(a,b),3))
