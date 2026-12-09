import re, pandas as pd
D='datos/'
def cargar(contenido=True, sin_prensa=True):
    d=pd.read_csv(D+'cables_argentina_2000_2010.csv')
    d['anio']=pd.to_datetime(d.created,errors='coerce').dt.year
    if contenido: d=d[d.relevancia!='solo_destinatario']
    if sin_prensa:
        t=d.tags.fillna('')+' '+d.subject.fillna('')
        d=d[~t.str.contains(r'\bKMDR\b|\bOPRC\b|MEDIA REACTION',regex=True)]
    return d.copy()
PAGE=re.compile(r'^\s*(PAGE \d+.*|(UN)?CLASSIFIED.*|CONFIDENTIAL\s*|SECRET\s*|SENSITIVE\s*|NNNN.*)$',re.M)
def limpiar(body):
    b=body or ''
    i=b.find('SUBJECT:')
    if i>=0: b=b[i:]
    b=PAGE.sub(' ',b)
    b=re.sub(r'\s+',' ',b)
    return b
def oraciones(t):
    t=re.sub(r'¶\s*\d+\.?',' . ',t)
    s=re.split(r'(?<=[.!?])\s+(?=[(\-"A-Z0-9])',t)
    return [x.strip() for x in s if len(x.strip())>20]
def mayus(s):
    L=[c for c in s if c.isalpha()]
    return len(L)>0 and sum(c.isupper() for c in L)/len(L)>0.7

# Gazetteer de figuras públicas (patrón regex sobre texto; el orden importa: primero lo más específico)
FIGURAS=[
 ('Cristina Fernández de Kirchner',r"\bCFK\b|\bCristina\b|Fernandez de Kirchner|Senator Kirchner|First Lady|Mrs\.? Kirchner"),
 ('Néstor Kirchner',r"\bNestor\b|\bNK\b|Former President Kirchner|ex-President Kirchner|\bKirchner\b(?!s|'s administration|ism|ist)"),
 ('Alberto Fernández',r"Alberto Fernandez"),
 ('Aníbal Fernández',r"Anibal Fernandez"),
 ('Sergio Massa',r"\bMassa\b"),
 ('Julio De Vido',r"De ?Vido"),
 ('Jorge Taiana',r"\bTaiana\b"),
 ('Rafael Bielsa',r"\bBielsa\b"),
 ('Héctor Timerman',r"\bTimerman\b"),
 ('Roberto García Moritán',r"Garcia Moritan"),
 ('Roberto Lavagna',r"\bLavagna\b"),
 ('Felisa Miceli',r"\bMiceli\b"),
 ('Martín Lousteau',r"\bLousteau\b"),
 ('Amado Boudou',r"\bBoudou\b"),
 ('Martín Redrado',r"\bRedrado\b"),
 ('Guillermo Moreno',r"Guillermo Moreno|Secretary Moreno|\bMoreno\b(?= (said|told|has|is|was))"),
 ('Nilda Garré',r"\bGarre\b"),
 ('Daniel Scioli',r"\bScioli\b"),
 ('Mauricio Macri',r"\bMacri\b"),
 ('Elisa Carrió',r"\bCarrio\b"),
 ('Julio Cobos',r"\bCobos\b"),
 ('Francisco de Narváez',r"De ?Narvaez"),
 ('Felipe Solá',r"Felipe Sola|\bSola\b(?! *,)(?<!Morales Sola)"),
 ('Eduardo Duhalde',r"\bDuhalde\b"),
 ('Carlos Menem',r"\bMenem\b"),
 ('Fernando de la Rúa',r"De ?la ?Rua"),
 ('Adolfo Rodríguez Saá',r"Rodriguez Saa"),
 ('Domingo Cavallo',r"\bCavallo\b"),
 ('Jorge Remes Lenicov',r"Remes Lenicov|\bRemes\b"),
 ('Ricardo López Murphy',r"Lopez Murphy"),
 ('Gerardo Morales',r"Gerardo Morales"),
 ('Hugo Moyano',r"\bMoyano\b"),
 ('Alberto Nisman',r"\bNisman\b"),
 ('Carlos Zannini',r"\bZannini\b"),
 ('Hermes Binner',r"\bBinner\b"),
 ('Graciela Ocaña',r"\bOcana\b"),
 ('Luis D\'Elía',r"D'?Elia\b"),
 ('Juan Carlos Romero',r"Juan Carlos Romero|Senator Romero"),
 ('Margarita Stolbizer',r"\bStolbizer\b"),
 ('Ricardo Lorenzetti',r"\bLorenzetti\b"),
]
FIG_RE=[(n,re.compile(p,re.I if False else 0)) for n,p in FIGURAS]
def figuras_en(texto, anio=None):
    t=texto.title() if mayus(texto) else texto
    out=[]
    for n,p in FIG_RE:
        tt=t
        if n=='Néstor Kirchner': tt=re.sub(r"Fernandez de Kirchner|Cristina (Fernandez )?(de )?Kirchner|Senator Kirchner|Mrs\.? Kirchner|CFK","",t)
        if p.search(tt):
            out.append(n)
    # "President Kirchner" después de dic-2007 es CFK
    if anio and anio>=2008 and 'Néstor Kirchner' in out and re.search(r"President Kirchner",t) and not re.search(r"Former President|ex-President|Nestor",t):
        out=[x for x in out if x!='Néstor Kirchner']+(['Cristina Fernández de Kirchner'] if 'Cristina Fernández de Kirchner' not in out else [])
    return out
def primera_figura(texto, anio=None):
    t=texto.title() if mayus(texto) else texto
    best=None
    for n in figuras_en(texto,anio):
        p=dict(FIG_RE)[n]; m=p.search(t)
        pos=m.start() if m else 10**6
        if n=='Cristina Fernández de Kirchner' and anio and anio>=2008 and re.search('President Kirchner',t): pos=min(pos,t.find('President Kirchner'))
        if best is None or pos<best[0]: best=(pos,n)
    return best[1] if best else None
