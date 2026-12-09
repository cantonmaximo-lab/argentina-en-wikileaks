import pandas as pd,re,json,random,sys
from collections import Counter
a=pd.read_pickle('tmp/base.pkl')
AR=re.compile(r'ARGEN-?\s*TIN|BUENOS\s+AIRES|\bGOA\b|KIRCHNER|\bCFK\b')
BA=a.origin.str.contains('Buenos Aires',na=False)
PART=[('PJ (justicialismo)',r"\bPJ\b|JUSTICIALIST|PARTIDO JUSTICIALISTA|PERONIST PARTY"),
('Frente para la Victoria',r"\bFPV\b|FRENTE PARA LA VICTORIA|FRONT FOR (THE )?VICTORY|VICTORY FRONT"),
('Peronismo disidente',r"DISSIDENT PERONIS|PERONISMO FEDERAL|FEDERAL PERONIS|NON-KIRCHNER(IST)? PERONIS|ANTI-KIRCHNER(IST)? PERONIS"),
('UCR (radicalismo)',r"\bUCR\b|RADICAL CIVIC UNION|UNION CIVICA RADICAL|RADICAL PARTY|\bK[- ]RADICALS?\b|RADICALES K|RADICAL (GOVERNOR|LEADER|DEPUTY|DEPUTIES|SENATOR|MAYOR|PARTY|CONVENTION)"),
('PRO',r"PROPUESTA REPUBLICA|REPUBLICAN PROPOSAL|COMPROMISO PARA EL CAMBIO|UNION[- ]PRO\b|\(PRO\)|\bPRO (PARTY|ALLIANCE|SLATE|CANDIDATES?|LEGISLATORS?|DEPUTY|DEPUTIES|BLOC)\b|MACRI'?S PRO\b|CENTER-RIGHT PRO\b|LEADER OF (THE )?PRO\b"),
('ARI / Coalición Cívica',r"\bARI\b|CIVIC COALITION|COALICION CIVICA|AFFIRMATION FOR AN EGALITARIAN"),
('Partido Socialista',r"SOCIALIST PARTY|PARTIDO SOCIALISTA"),
('Recrear',r"\bRECREAR\b"),
('Frepaso / Frente Grande',r"FREPASO|FRENTE GRANDE")]
NEG={'Partido Socialista':re.compile(r'VENEZUEL|CHILE|BOLIVIA|URUGUAY|SPAIN|SPANISH|PUSV|LAGOS|BACHELET|MORALES|GARGANO|CODELCO|FRANCE|FRENCH|ITALY|PORTUG')}
def sents(x): return re.split(r'(?<=[.;:])\s+(?=[(A-Z"])',x)
def run(show=()):
    out={}
    for name,p in PART:
        rx=re.compile(p)
        def f(ps,ba):
            hp=[x for x in ps if rx.search(x) and (ba or AR.search(x))] if (ba or name!='Partido Socialista') else []
            if name in NEG: hp=[y for x in hp for y in sents(x) if rx.search(y) and not NEG[name].search(y)]
            return sum(len(rx.findall(x)) for x in hp),hp
        hc=[f(ps,b) for ps,b in zip(a.PU,BA)]
        hits=pd.Series([h for h,_ in hc],index=a.index)
        inc=hits>0
        out[name]=(a.index[inc],hits[inc],{i:hc[j][1] for j,i in enumerate(a.index) if hc[j][0]})
        s=a[inc]
        print(f"{name:26} n={len(s)} BA={BA[inc].sum()} años={s.anio.value_counts().sort_index().to_dict()}")
        if name in show:
            random.seed(3)
            for i in random.sample(list(s.index),min(12,len(s))):
                x=out[name][2][i][0]; m=rx.search(x).start()
                print('   ',a.ref_id[i],'|',x[max(0,m-110):m+90])
    return out,PART
if __name__=='__main__': run(tuple(sys.argv[1:]))
