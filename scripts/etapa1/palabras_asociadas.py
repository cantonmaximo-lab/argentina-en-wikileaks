import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np, spacy, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from comun import *
nlp=spacy.load('en_core_web_sm',disable=['ner','parser'])
S=pd.read_csv('salida/retratos_oraciones.csv')
PAT=dict(FIG_RE)
STOP=set(nlp.Defaults.stop_words)|set("""say tell said told ambassador emboff poloff econoff dcm goa gob argentina argentine argentines president minister ministry government kirchner cristina nestor cfk nk fernandez mrs senator secretary foreign economy also would could may might one two three year years month week day time new comment summary end para ref reftel sbu u.s. usg united states buenos aires conversation meeting note noted us state cable mr ms sipdis martin jaime devido jose antonio luis carrio wayne riley saiegh kroszner""".split())
W=10
rows=[]
docs=nlp.pipe([o.title() if mayus(o) else o for o in S.oracion],batch_size=512)
for (fig,o),doc in zip(zip(S.figura,S.oracion),docs):
    t=doc.text; pos=[m.start() for m in PAT[fig].finditer(t)]
    if not pos: continue
    toks=[x for x in doc]
    idx=[i for i,x in enumerate(toks) if any(abs(x.idx-p)<3 for p in pos)]
    if not idx: continue
    namewords={w.lower() for w in re.findall(r"\w+",fig)}
    for i,x in enumerate(toks):
        if min(abs(i-j) for j in idx)>W: continue
        if x.pos_ not in ('NOUN','ADJ','VERB','PROPN'): continue
        l=x.lemma_.lower()
        if l in STOP or l in namewords or not re.fullmatch(r"[a-z][a-z\-]{2,}",l): continue
        rows.append((fig,l))
C=pd.DataFrame(rows,columns=['figura','palabra']).value_counts().unstack(fill_value=0)
C=C.loc[:,C.sum()>=5]
tot=C.sum(0); a0=tot/tot.sum()*500
res=[]
for f in C.index:
    y=C.loc[f]; yr=tot-y; n1,n2,A0=y.sum(),yr.sum(),a0.sum()
    d=np.log((y+a0)/(n1+A0-y-a0))-np.log((yr+a0)/(n2+A0-yr-a0)); z=d/np.sqrt(1/(y+a0)+1/(yr+a0))
    for w,zz in z[y>=4].sort_values(ascending=False).head(15).items(): res.append((f,w,int(y[w]),round(float(zz),2)))
R=pd.DataFrame(res,columns=['figura','palabra','frecuencia','z'])
R.to_csv('salida/retratos_palabras_asociadas.csv',index=False)
FOC=['Néstor Kirchner','Cristina Fernández de Kirchner','Jorge Taiana','Martín Redrado','Julio De Vido','Felisa Miceli','Mauricio Macri','Daniel Scioli','Julio Cobos','Sergio Massa','Martín Lousteau','Amado Boudou','Guillermo Moreno','Elisa Carrió','Roberto Lavagna','Eduardo Duhalde']
FOC=[f for f in FOC if f in set(R.figura)]
fig,axs=plt.subplots(4,4,figsize=(14,15))
for ax,f in zip(axs.flat,FOC):
    g=R[R.figura==f].head(10)[::-1]
    ax.barh(g.palabra,g.z,color='#4a6fa5'); ax.set_title(f,loc='left',fontsize=10,fontweight='bold')
    ax.tick_params(labelsize=8); ax.spines[['top','right']].set_visible(False); ax.set_xlabel('z (log-odds)',fontsize=7)
for ax in axs.flat[len(FOC):]: ax.axis('off')
fig.suptitle('Palabras más asociadas a cada figura en los cables (±10 palabras alrededor de su nombre)\nComparación contra las demás figuras; log-odds con prior informativo (Monroe, Colaresi y Quinn 2008)',x=0.01,ha='left',fontsize=11)
plt.tight_layout(rect=[0,0,1,0.96]); plt.savefig('salida/figuras/retratos_palabras_asociadas.png',dpi=170)
for f in FOC: print(f,':',', '.join(R[R.figura==f].palabra.head(12)))
