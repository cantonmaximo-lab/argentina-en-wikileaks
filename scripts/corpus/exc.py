import pandas as pd,re,json
P='datos/'
a=pd.read_csv(P+'cables_argentina_2000_2010.csv')
cr=a[(a.anio<=2004)&(a.menciones_texto>0)]
ACR=set('US USG GOA GOB GOC IMF EU UN OAS NATO WTO IDB OECD FTAA MERCOSUR SOUTHCOM DOD DEA FBI CIA USUN NSC AMIA PRC UK GDP USD ARG FMLN FARC ELN WHA EB INR PM FM MFA SIPDIS NOFORN HIV AIDS TIP II III IV G-7 G-8 G7 G8 UNSC UNHCR UNGA OPIC EXIM USAID AID ILO IAEA NPT OPEC CEO SEC DOS DHS ICC'.split())
def sentence_case(t):
    letters=[c for c in t if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters)/len(letters)<0.6: return t
    t=t.lower()
    t=re.sub(r'(^|[.!?]\s+|\(\s*)([a-záéíóúñ])',lambda m:m.group(1)+m.group(2).upper(),t)
    def fix(m):
        w=m.group(0); return w.upper() if w.upper() in ACR else w
    t=re.sub(r"\b[\w-]+\b",fix,t)
    for name in ['argentina','argentine','argentines','argentinian','buenos aires','brazil','chile','uruguay','paraguay','bolivia','venezuela','peru','mexico','spain','italy','france','germany','japan','china','washington','europe','latin america','south america','hemisphere','duhalde','de la rua','cavallo','menem','kirchner','lavagna','remes','ruckauf','bielsa','lula','chavez','cardoso','lagos','batlle','bush','powell','o\'neill','taylor','kohler','krueger','rodriguez saa','alfonsin','sapag','bush administration','congress','senate','treasury']:
        t=re.sub(r'\b'+re.escape(name)+r'\b',lambda m:' '.join(w[:1].upper()+w[1:] for w in m.group(0).split(' ')),t)
    return t
pat=re.compile(r'(?i)argen-?\s*tin\w*|buenos\s+aires')
def clean(s):
    s=re.sub(r'¶\s*','',s); s=re.sub(r'-\s*\n\s*','',s); s=re.sub(r'\s+',' ',s).strip()
    s=re.sub(r'^\d+\.\s*','',s); s=re.sub(r'^\((U|C|S|SBU|C/NF|S/NF)\)\s*','',s)
    return s
def excerpt(b):
    b=str(b); m=re.search(r'(?m)^\s*SUBJECT:',b); c=b[m.end():] if m else b
    # split paragraphs on blank lines or numbered paragraphs
    paras=[p for p in re.split(r'\n\s*\n|(?=¶\d)|(?=\n\s*\d{1,2}\.\s+\()',c) if p.strip()]
    hits=[clean(p) for p in paras if pat.search(p)]
    hits=[h for h in hits if len(h)>20]
    if not hits: return ''
    h=hits[0]
    if len(h)>700:
        i=pat.search(h).start(); st=h.rfind('. ',0,max(0,i-250)); st=0 if st<0 else st+2
        en=h.find('. ',i+300); en=len(h) if en<0 else en+1
        h=('… ' if st>0 else '')+h[st:en]+(' …' if en<len(h) else '')
    return sentence_case(h)
out=[]
for r in cr.itertuples():
    out.append({'id':r.ref_id,'f':r.fecha,'o':r.origin,'s':sentence_case(str(r.subject)) if r.subject==r.subject else '(sin asunto)','c':r.classification,'n':int(r.menciones_texto),'r':r.relevancia,'ex':excerpt(r.body)})
json.dump(out,open('tmp/crisis.json','w'),ensure_ascii=False)
import random;random.seed(3)
for x in random.sample(out,3)+[o for o in out if o['id'].startswith('01')][:2]: print(x['id'],x['s'],'\n  ',x['ex'][:600],'\n')
print(sum(1 for o in out if not o['ex']))
