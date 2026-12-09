import pandas as pd,re,json,random,sys
a=pd.read_pickle('tmp/base.pkl')
AR=re.compile(r'ARGEN-?\s*TIN|\bGOA\b|KIRCHNER|\bCFK\b|TAIANA|BIELSA|DE VIDO|CASA ROSADA|\bGOA\'S')
CTRY=re.compile(r'\b(BRAZIL|CHILE|URUGUAY|PARAGUAY|BOLIVIA|PERU|ECUADOR|COLOMBIA|VENEZUELA|MEXICO|CANADA|FRANCE|GERMANY|ITALY|SPAIN|JAPAN|INDIA|CHINA|RUSSIA|UK|UNITED KINGDOM|AUSTRALIA|SOUTH AFRICA|KOREA|TURKEY|POLAND|NETHERLANDS|BELGIUM|NORWAY|EGYPT|INDONESIA|ISRAEL|IRAN|CUBA|NIGERIA|PAKISTAN|ARGENTINA|UNITED STATES|U\.S\.)\b')
SU=a.subject.fillna('').str.upper(); BA=a.origin.str.contains('Buenos Aires',na=False)
T=json.load(open('tmp/T2.json'))
REL=re.compile(r'VISIT|AGREEMENT|ACCORD|\\bTRADE|INVEST|IMPORT|EXPORT|AMBASSADOR|EMBASSY|BILATERAL|COOPERAT|SWAP|DEAL|RELATION|TIES|DELEGATION|PIPELINE|LOAN|MILITARY|DEFENSE|PURCHAS|SALE|PARTNER|MARKET|TRIP|MEET|COMPAN|FIRM|\\bCONTRACTS?\\b|BARRIER|PROTECTION|ALLY|ALLIANCE|STRATEG|AXIS|FINANC|CREDIT|RAIL|NUCLEAR|REACTOR|ENERGY|GAS|OIL|SOY|BEEF|STEEL|TEXTILE|SHOE|FOOTWEAR')
YR=[0]
SUM_CORE=re.compile(r"\bFTAA\b|\bALCA\b|COUNTER-?SUMMIT|ANTI-?SUMMIT|PEOPLE'?S'? SUMMIT|CUMBRE DE LOS PUEBLOS")
def sents(ps): return [s for x in ps for s in re.split(r'(?<=[.;:])\s+(?=[(A-Z"])',x)]
def ok_sent(k,rx,s):
    if not rx.search(s): return False
    if len(set(CTRY.findall(s)))>=4: return False
    if k=='cumbre':
        if re.search(r'TRINIDAD|PORT OF SPAIN|FIFTH SUMMIT|CARTAGENA|2009 SUMMIT|APRIL SUMMIT',s) and 'MAR DEL PLATA' not in s: return False
        mdp=bool(re.search(r'MAR DEL PLATA',s)) and bool(re.search(r'SUMMIT|CUMBRE|BUSH|CHAVEZ|FTAA|PROTEST|RIOT|2005',s))
        soa=bool(re.search(r'SUMMIT OF THE AMERICAS',s)) and (YR[0]==2005 or bool(re.search(r'2005|MAR DEL PLATA|FOURTH|IV SUMMIT|ARGENTINA HOSTED|ARGENTINA WILL HOST',s)))
        ftaa=bool(re.search(r"\bFTAA\b|\bALCA\b|COUNTER-?SUMMIT|ANTI-?SUMMIT|PEOPLE'?S'? SUMMIT|CUMBRE DE LOS PUEBLOS",s)) and bool(AR.search(s) or re.search(r'CHAVEZ|MAR DEL PLATA',s))
        return mdp or soa or ftaa
    if k in ('china','rusia','venezuela'):
        s2=re.sub(r'G-?77 (AND|PLUS|\+) CHINA|U\.?S\.?-RUSSIAN|(MEETING|FORUM|CONFERENCE|SUMMIT) IN (BEIJING|MOSCOW)|RUSSIAN (FINANCIAL |DEBT )?(CRISIS|DEFAULT)','',s)
        if not rx.search(s2): return False
        if len(set(CTRY.findall(s2)))>=3: return False
        return bool(AR.search(s2)) and bool(REL.search(s2))
    return bool(AR.search(s)) or (k=='soja')
def run(k,show=0,seed=11):
    rx=re.compile(T[k])
    def f(ps):
        ss=[s for s in sents(ps) if ok_sent(k,rx,s)]
        return sum(len(rx.findall(s)) for s in ss), ss
    out=[]
    for y,ps in zip(a.anio,a.PU):
        YR[0]=y; out.append(f(ps))
    hc=pd.Series(out,index=a.index); hits=hc.map(lambda t:t[0])
    subj=SU.map(lambda s:bool(rx.search(s)))&(SU.str.contains('ARGENTIN')|(BA&~SU.str.contains(';')&~SU.str.contains('MEDIA REACTION')))
    if k=='soja': inc=(hits>0)&(BA|subj|hc.map(lambda t:any(AR.search(x) for x in t[1])))
    elif k in ('china','rusia','venezuela'):
        MR=SU.str.contains('MEDIA REACTION')|a.tags.fillna('').str.contains(r'\bKMDR\b|\bOPRC\b')|SU.str.contains(';')
        POST={'china':'Beijing|Shanghai|Guangzhou|Chengdu|Shenyang|Hong Kong','rusia':'Moscow|Yekaterinburg|Vladivostok|St Petersburg','venezuela':'Caracas|Maracaibo'}[k]
        ORG=BA|a.origin.str.contains(POST,na=False)|SU.str.contains('ARGENTIN')
        subj2=SU.map(lambda x:bool(rx.search(x)))&~MR&(BA|SU.str.contains('ARGENTIN'))
        inc=(((hits>0)&ORG)|subj2)&~MR; subj=subj2
    else: inc=(hits>0)|(subj&(k!='cumbre'))
    s=a[inc]; foco=((hits[inc]>=3)|subj[inc])
    print(f'{k:10} n={len(s)} foco={foco.sum()} BA={BA[inc].sum()} años={s.anio.value_counts().sort_index().to_dict()}')
    if show:
        random.seed(seed)
        for rid in random.sample(list(s.ref_id),min(show,len(s))):
            i=a.index[a.ref_id==rid][0]; ss=hc[i][1]
            print('  ',rid,'|',str(a.subject[i])[:45],'|',(ss[0][:260] if ss else '[asunto]'))
    return s.ref_id.tolist(),hits[inc],subj[inc],hc[inc]
if __name__=='__main__':
    for arg in sys.argv[1:]:
        k,n=arg.split(':'); run(k,int(n))
