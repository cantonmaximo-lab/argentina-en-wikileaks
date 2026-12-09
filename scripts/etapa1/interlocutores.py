import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, spacy
from comun import *
nlp=spacy.load('en_core_web_sm',disable=['lemmatizer'])
OFF=r"(?:the\s+)?(?:ambassador|amb|charge(?: d'affaires)?|dcm|polcouns|econcouns|pol/?econ ?couns|pol(?:mil)?offs?|econoffs?|emboffs?|embassy officials?|embassy|labatt|legatt|deputy chief of mission|us|u\.s\. officials?|visiting [a-z/ ]+|a/s \w+|das \w+)"
P_TOLD=re.compile(r"([^.;:]{3,170}?)\s+(?:also |later |privately |separately )?(?:told|informed|assured|confided to|explained to|briefed|complained to|warned|admitted to|stressed to|lamented to|noted to)\s+"+OFF+r"\b",re.I)
P_MET=re.compile(r"\b"+OFF+r"\s+(?:also\s+)?(?:met|meets|spoke|lunched|dined|called on|meeting)\s+(?:with\s+)?([^.;:]{3,160})",re.I)
OFFT=re.compile(r"\b(ambassador|charge|dcm|polcouns|econcouns|poloffs?|polmiloffs?|econoffs?|emboffs?|embassy|labatt|legatt|deputy chief of mission)\b",re.I)
ROLES=[
 ('Diplomáticos y organismos internacionales',r"\b(brazilian|chilean|uruguayan|paraguayan|bolivian|venezuelan|spanish|italian|french|british|german|chinese|israeli|iranian|canadian|mexican|japanese|eu|european|swiss|dutch|korean|indian|russian) (ambassador|diplomat|embassy|charge|counselor|official|dcm|minister counselor|financial attache)|\bdiplomatic corps\b|\bforeign diplomats?\b|\b(oas|un|imf|world bank|idb|iadb|ilo) (official|representative|advisor|secretary|country)|\binsulza\b|\b(idb|iadb|world bank|wb|imf|oas|ilo|fatf|un agency|undp|unicef)\b"),
 ('Justicia',r"\b(judge|prosecutor|fiscal|supreme court|court|justice (?!minister)|magistrate|attorney general|nisman)\b"),
 ('Seguridad y defensa',r"\b(police|military|army|navy|air force|armed forces|gendarmer\w*|prefectura|admiral|colonel|brigadier|lieutenant|commander|brigade|intelligence|side|psa|gen\.)\b"),
 ('Periodistas y medios',r"\b(journalists?|reporters?|editors?|columnist|clarin|la nacion|pagina|perfil|infobae|newspaper|television|radio|anchor)\b"),
 ('Analistas y académicos',r"\b(analysts?|economists?|pollsters?|consultants?|consultancy|think tank|academics?|professor|scholar|historian|political scientist|researcher|university|mora y araujo)\b"),
 ('Derechos humanos y ONG',r"\b(ngos?|human rights (?!secretar)|cels|abuelas|madres|transparency|poder ciudadano|activists?|foundation|non-governmental)\b"),
 ('Iglesia y comunidades',r"\b(bishop|cardinal|church|priest|catholic|jewish|daia|amia|rabbi|muslim|community leaders?)\b"),
 ('Sindicatos y movimientos sociales',r"\b((?<!civic )union|unions|cgt|cta|piquetero\w*|labor leaders?|social movement|farmers?|rural society|sociedad rural|cra|coninagro|federacion agraria|agrarian|ag sector)\b"),
 ('Oposición y partidos',r"\b(running[- ]mate|opposition|candidate|campaign manager|campaign)\b"),
 ('Gobierno nacional',r"\b(deputy director|director general|desk|counselor|foreign minister|minister|ministry|mfa|cabinet chief|chief of cabinet|secretary general|secretary of|[a-z]+ secretary|secretariat|undersecretary|under secretary|u/s|vice minister|deputy (foreign )?minister|deputy secretary|casa rosada|goa|presidential|national director|director of the office|office of public|central bank|bcra|afip|indec|anses|arn|regulator|ambassador to|foreign ministry|government official|official|officials)\b"),
 ('Empresas y finanzas',r"\b(businessm[ae]n|business|executives?|ceo|company|companies|firm|banks?|banco|bankers?|investors?|chamber|uia|amcham|industrial(ist)?|general manager|managing director|country manager|manager|entrepreneur|corporation|mogul|private argentine|cargill|exxonmobil|repsol|ypf)\b"),
 ('Legislativo',r"\b(deputy|deputies|senator|senate|congressman|congresswoman|legislator|lawmaker|congress)\b"),
 ('Gobierno provincial o municipal',r"\b(governor|mayor|provincial|municipal|city government|intendente)\b"),
 ('Oposición y partidos',r"\b(ucr|radical|pro|propuesta republicana|ari|coalicion civica|civic coalition|party|peronist|pj|campaign|kirchnerist|dissident)\b"),
]
TIT=set("""court officer director counselor representative the a an mfa foreign minister ministry deputy senator senate governor mayor president vice secretary general chief cabinet under undersecretary ambassador director national judge prosecutor federal former acting first lady economy planning interior justice defense security health labor education production of and for to tucuman salta mendoza cordoba buenos aires province provincial city opposition radical peronist argentine leading planning energy bcra afip indec ucr pj fpv ari pro c sbu s u ref comment summary""".split())
VAGOS=re.compile(r"^(he|she|they|we|it|everyone|each|several|many|some|one|this|these|those|staffers?|officials?|contacts?|sources?)\b",re.I)
def rol(s):
    n=nombre(s); s2=s
    if n and len(n.split())>=2 and n.split()[-1].lower() not in TIT: s2=re.sub(r"\b"+re.escape(n.split()[-1])+r"\b"," ",s)
    s2=s2.lower()
    for r,p in ROLES:
        if re.search(p,s2): return r
    return ''
NAMERUN=re.compile(r"((?:[A-ZÁÉÍÓÚÑ][a-záéíóúñ'\-]+|de|del|la|De|Del)(?:\s+(?:[A-ZÁÉÍÓÚÑ][a-záéíóúñ'\-]+|de|del|la|y)){0,5})")
def nombre(span):
    t=span.title() if mayus(span) else span
    best=''
    for m in NAMERUN.finditer(t):
        toks=m.group(1).split()
        while toks and toks[0].lower() in TIT: toks=toks[1:]
        while toks and toks[-1].lower() in {'de','del','la','y','of'}: toks=toks[:-1]
        if toks and not all(x.lower() in TIT for x in toks): best=' '.join(toks)
    return best
def recortar(span,modo):
    s=re.sub(r"^\s*\(?[A-Z]{1,3}\)\s*","",span)
    s=re.sub(r"^.*\b(?:summary|comment|end comment|on \w+ \d+|in a [\w\- ]+ meeting|during an? [^,]+|recently|in \d{4})\s*,\s*","",s,flags=re.I)
    if modo=='met':
        s=re.split(r"\b(?:on|in|at|to discuss|to review|who|which|regarding|about|for|and discussed)\b",s,maxsplit=1)[0]
        s=re.sub(r"^\w+ \d+ (?:with )?","",s)
        s=re.sub(r"^(separately|also|again|privately) (with )?","",s,flags=re.I)
    s=re.sub(r"^(with )","",s.strip(' ,()-'),flags=re.I)
    return s[-170:]
d=cargar()
ba=d[d.origin=='Embassy Buenos Aires']
filas=[]
for r in ba.itertuples():
    t=limpiar(r.body)
    for i,o in enumerate(oraciones(t)):
        if len(o)>900: continue
        for pat,modo in ((P_TOLD,'told'),(P_MET,'met')):
            for m in pat.finditer(o):
                g=m.group(1)
                if modo=='met' and m.re is P_MET: pass
                span=recortar(g,modo)
                if not span or OFFT.fullmatch(span.strip()): continue
                protegido=bool(re.search(r'\((strictly )?protect\)',o,re.I))
                if VAGOS.match(span): continue
                ctx=re.sub(r"\b(close to|of|for|under|to|with|by|from)\s+(President|Former President|Minister)?\s*[A-Z][\w ]{0,30}$","",span)
                sp2=re.sub(r'"[^"]*"','',span)
                sp2=re.sub(r"\b(close to|aligned with|critic of|aide to|advisor to|adviser to|running[- ]mate of|protege of|confidant of|ally of|spokes\w+ for|staff\w* (of|for|from)|member of)\b.*","",sp2,flags=re.I)
                sp2=re.sub(r"\b\w+'s\b","",sp2)
                fs=figuras_en(sp2,r.anio)
                fig=None
                if fs:
                    t2=sp2.title() if mayus(sp2) else sp2
                    fig=max(fs,key=lambda n:max([mm.start() for mm in dict(FIG_RE)[n].finditer(t2)] or [-1]))
                of=OFFT.search(m.group(0).replace(g,''))
                filas.append(dict(ref_id=r.ref_id,anio=r.anio,tags=r.tags,modo=modo,span=span,figura=fig,funcionario_eeuu=(of.group(1).lower() if of else ''),
                    nombre=nombre(span),rol=rol(span),protegido=protegido,oracion=o[:500]))
x=pd.DataFrame(filas).drop_duplicates(['ref_id','span'])
# resolver rol por apellido con diccionario global
x['apellido']=x.nombre.fillna('').str.split().str[-1].str.lower()
ok=x[(x.rol!='')&(x.nombre.fillna('').str.split().str.len()>=2)]
amb=ok.groupby('apellido').rol.agg(lambda s:s.value_counts(normalize=True).iloc[0])
dic=ok.groupby('apellido').rol.agg(lambda s:s.value_counts().index[0])
dic=dic[(amb>=0.8)&~dic.index.isin(['gonzalez','lopez','garcia','rodriguez','perez','martinez','gomez','sanchez','diaz','romero','alvarez','torres','ruiz','ramirez','flores','benitez','acosta','medina','herrera','suarez','aguirre','gimenez','gutierrez','pereyra','rojas','molina','castro','ortiz','silva','nunez','luna','juarez','cabrera','rios','ferreyra','godoy','morales','dominguez','moreno','peralta','vega','carrizo','quiroga','ponce','vazquez','sosa'])]
canon=ok.groupby('apellido').nombre.agg(lambda s:s.value_counts().index[0])
f=(x.rol=='')&x.apellido.isin(dic.index)&(x.apellido.str.len()>3)
x.loc[f,'rol']=x.loc[f,'apellido'].map(dic)
x['nombre_canon']=x.apellido.map(canon).fillna(x.nombre)
x=x[(x.rol!='')|(x.nombre.fillna('').str.split().str.len()>=2)]
x.loc[x.rol=='','rol']='Sin rol identificable'
x.to_csv('salida/interlocutores_crudo.csv',index=False)
print(len(x), x.ref_id.nunique(), 'cables de', len(ba))
print(x.rol.value_counts())
print(x.modo.value_counts())
