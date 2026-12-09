"""Muestra aleatoria estratificada de retratos (v2). Semilla 20261209.
Universo: oraciones con una sola figura (retratos_oraciones.csv, que ya excluye copias
'solo_destinatario' y resúmenes de prensa), 12 figuras, sin homónimos y sin textos repetidos."""
import pandas as pd, numpy as np
SEED=20261209; N=35; NMAX=80
o=pd.read_csv('salida/retratos_oraciones.csv')
F=['Cristina Fernández de Kirchner','Néstor Kirchner','Jorge Taiana','Martín Redrado','Julio De Vido','Daniel Scioli','Julio Cobos','Felisa Miceli','Mauricio Macri','Sergio Massa','Guillermo Moreno','Elisa Carrió']
o=o[o.figura.isin(F)].iloc[:,:5]
n0=len(o)
hom=o.oracion.str.contains(r'Alicia Kirchner|M[aá]ximo Kirchner|Moreno Ocampo|Luis Moreno')
o=o[~hom]; n1=len(o)
o=o.drop_duplicates('oracion'); n2=len(o)
o=o.reset_index(drop=True); o['uid']=o.index
o.to_csv('salida/retratos_universo_v2.csv',index=False)
rng=np.random.default_rng(SEED)
M=[]
for f in F:
    s=o[o.figura==f]; M.append(s.loc[rng.choice(s.index,size=min(N,len(s)),replace=False)])
M=pd.concat(M).sample(frac=1,random_state=SEED).reset_index(drop=True); M['cid']=M.index
M.to_csv('salida/retratos_muestra_v2.csv',index=False)
# submuestra para doble codificación de Max: 80 sorteadas, estratificadas (6-7 por figura)
sub=M.groupby('figura',group_keys=False).apply(lambda g:g.sample(7 if g.name in F[:8] else 6,random_state=SEED))
sub=sub.sample(frac=1,random_state=SEED)
sub[['cid']].to_csv('salida/retratos_sub_max_v2.csv',index=False)
print(n0,n1,n2,len(M),len(sub)); print(o.figura.value_counts())
