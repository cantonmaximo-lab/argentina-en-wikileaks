import pandas as pd,re,json,numpy as np,sys
sys.path.insert(0,'tmp')
from collections import Counter
import partidos as P
out,PART=P.run()
a=P.a
STOP=set("""the a an and or of to in on for with by at from as is was were be been are that this which who whom whose it its their they them he she his her we our us not but also has have had will would could may might can about after before over under into than then there these those such more most other some any all no very just only said says say told tell according noted note added stated claimed comment end summary para ref reftel sbu goa argentina argentine argentines buenos aires province provincial city national party parties political politics president vice former current leader leaders member members mr ms embassy ambassador poloff emboff dcm one two three four five first second new year years month week day time per percent while both between however well since during against within without because through where when what how why own much many even still among including include includes may june july august nestor mauricio felipe luis alberto carlos roberto gerardo elisa margarita patricia federico francisco ricardo esteban hermes julio daniel jose juan eduardo cristina san him her total hold served formed tried leave lost rua santa absence september october november december january february march april""".split())
PW={'PJ (justicialismo)':'pj justicialist justicialista peronist peronists','Frente para la Victoria':'fpv frente victoria front victory','Peronismo disidente':'dissident peronist peronists peronism federal','UCR (radicalismo)':'ucr radical radicals civic union','PRO':'pro propuesta republicana republican proposal','ARI / Coalición Cívica':'ari civic coalition coalicion civica affirmation egalitarian republic','Partido Socialista':'socialist socialists ps','Recrear':'recrear','Frepaso / Frente Grande':'frepaso frente grande'}
agg=open('tmp/agg.py').read(); m=re.search(r"P_=(\{.*?\})\n",agg); FIG=eval(m.group(1)); FIG.pop('Chávez (en cables AR)',None)
FIG.update({'Mauricio Macri':r'\bMACRI\b','Elisa Carrió':r'CARRIO','Francisco de Narváez':r'DE NARVAEZ','Felipe Solá':r'\bSOLA\b','Hermes Binner':r'BINNER','Ricardo López Murphy':r'LOPEZ MURPHY','Gerardo Morales':r'GERARDO MORALES','Carlos Reutemann':r'REUTEMANN','Margarita Stolbizer':r'STOLBIZER'})
FIG.pop('Macri',None)
win=Counter(); res=[]
for name,p in PART:
    rx=re.compile(p); idx,hits,paras=out[name]
    c=Counter(); figs=Counter()
    for i,ps in paras.items():
        txt=' '.join(ps)
        toks=re.findall(r"[A-Z][A-Z\-']+",txt)
        pos=[len(re.findall(r"[A-Z][A-Z\-']+",txt[:mm.start()])) for mm in rx.finditer(txt)]
        keep=set()
        for q in pos: keep.update(range(max(0,q-10),q+12))
        for j in keep:
            if j<len(toks):
                w=toks[j].lower().strip("-'")
                w=re.sub(r"'s$","",w)
                if len(w)>2 and w not in STOP and w not in PW[name].split() and not w.isdigit(): c[w]+=1
        for f,fp in FIG.items():
            if re.search(fp,txt): figs[f]+=1
    win[name]=c
    s=a.loc[idx]
    res.append({'p':name,'n':int(len(s)),'ba':int(s.origin.str.contains('Buenos Aires',na=False).sum()),
      'yrs':{str(y):int((s.anio==y).sum()) for y in range(2000,2011)},
      'figs':[[f,n] for f,n in figs.most_common(6)],'rx':p,
      'cls':{'sec':int(s.classification.fillna('').str.upper().str.contains('SECRET').sum()),'conf':int(s.classification.fillna('').str.upper().str.contains('CONFIDENTIAL').sum())}})
C=pd.DataFrame(win).fillna(0).T
C=C.loc[:,C.sum()>=5]; tot=C.sum(0); a0=tot/tot.sum()*500
for r in res:
    f=r['p']; y=C.loc[f]; yr=tot-y; n1,n2,A0=y.sum(),yr.sum(),a0.sum()
    d=np.log((y+a0)/(n1+A0-y-a0))-np.log((yr+a0)/(n2+A0-yr-a0)); z=d/np.sqrt(1/(y+a0)+1/(yr+a0))
    r['words']=[[w,int(y[w]),round(float(zz),2)] for w,zz in z[y>=3].sort_values(ascending=False).head(12).items()]
    print(r['p'],r['n'],r['yrs'],'|',', '.join(w[0] for w in r['words']),'|',r['figs'])
json.dump(res,open('tmp/partidos.json','w'),ensure_ascii=False,allow_nan=False)
pd.DataFrame([(r['p'],i) for r,(name,_) in zip(res,PART) for i in a.loc[out[name][0]].ref_id],columns=['partido','ref_id']).to_csv('datos/partidos_cables.csv',index=False)
