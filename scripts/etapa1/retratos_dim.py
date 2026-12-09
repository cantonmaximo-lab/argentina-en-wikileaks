import sys; sys.path.insert(0,'scripts')
import re, pandas as pd, numpy as np
from comun import *
d=cargar()
rows=[]
for r in d.itertuples():
    for o in oraciones(limpiar(r.body)):
        if len(o)>600: continue
        f=figuras_en(o,r.anio)
        if len(f)==1: rows.append((r.ref_id,r.anio,r.origin,f[0],o))
S=pd.DataFrame(rows,columns=['ref_id','anio','origin','figura','oracion'])
DIM={
 'Confrontación':r"confrontation|combative|aggressive|hostil|lash(?:ed|es)? out|belligeren|polariz|divisive|intransigen|hard-?line|harsh|populis|anti-(?:american|u\.?s\.?)|attack(?:ed|s|ing)? (?:the|his|her|critics|opposition|media|press)",
 'Pragmatismo':r"pragmati|moderate\b|conciliator|constructive|reasonable|flexib|market-friendly|orthodox|cooperative",
 'Competencia':r"\bcompetent|capable|\bable (?:negotiator|manager|politician|administrator|technocrat)|skilled|adept|savvy|well-respected|highly respected|technocrat|intelligent|astute|shrewd|smart\b",
 'Incompetencia':r"incompeten|inexperienc|ineffective|mismanag|improvis|clumsy|inept",
 'Opacidad o corrupción':r"erratic|unpredictab|unreliab|opaque|manipulat|distort|corrupt|kickback|scandal|\blie[sd]?\b|secretive|cronies|patronage|clientelis",
 'Poder y control':r"powerful|dominan|centraliz|authoritarian|concentrat\w* (?:of )?power|power concentrat|hegemon|strongman|micromanag|influential|\biron[- ]fist|tight grip|consolidat\w* (?:his |her |its )?power|calls? the shots|final say",
 'Debilidad':r"\bweak|vulnerab|isolated|embattled|declining (?:popularity|support|influence|approval)|in decline|unpopular|lame duck|beleaguered",
 'Popularidad':r"\bpopular\b|popularity|approval rating|\bpolls?\b|image rating",
 'Cercanía con EE.UU.':r"pro-(?:u\.?s\.?|american)|friendly (?:to|toward)s? (?:the )?(?:u\.?s|usg|united states)|cooperat\w* with (?:the )?(?:u\.?s|usg|united states|embassy)|close (?:ties|relationship) with (?:the )?(?:u\.?s|united states)|good friend",
}
PAT=dict(FIG_RE)
def cerca(o,fig,pat,ventana=70):
    t=o.title() if mayus(o) else o
    pos=[m.start() for m in PAT[fig].finditer(t)]
    if not pos: return False
    lo=o.lower()
    for m in re.finditer(pat,lo):
        if any(abs(m.start()-p)<=ventana for p in pos):
            pre=lo[max(0,m.start()-25):m.start()]
            if re.search(r"\b(not|no longer|hardly|never|less|than)\b",pre): continue
            return True
    return False
for k,p in DIM.items(): S[k]=[cerca(o,f,p) for o,f in zip(S.oracion,S.figura)]
S.to_csv('salida/retratos_oraciones.csv',index=False)
FOC=['Fernando de la Rúa','Adolfo Rodríguez Saá','Eduardo Duhalde','Néstor Kirchner','Cristina Fernández de Kirchner','Domingo Cavallo','Jorge Remes Lenicov','Roberto Lavagna','Felisa Miceli','Martín Lousteau','Amado Boudou','Martín Redrado','Julio De Vido','Guillermo Moreno','Alberto Fernández','Sergio Massa','Jorge Taiana','Mauricio Macri','Elisa Carrió','Julio Cobos','Daniel Scioli','Carlos Menem']
g=S[S.figura.isin(FOC)].groupby('figura')
T=(g[list(DIM)].mean()*100).round(1); T.insert(0,'oraciones',g.size())
T=T.sort_values('oraciones',ascending=False)
T.to_csv('salida/retratos_dimensiones.csv')
pd.set_option('display.width',250); print(T.to_string())
K=S[S.figura.isin(['Néstor Kirchner','Cristina Fernández de Kirchner'])]
t2=(K.groupby(['figura','anio'])[list(DIM)].mean()*100).round(1); t2.insert(0,'n',K.groupby(['figura','anio']).size())
t2.to_csv('salida/retratos_kirchner_por_anio.csv'); print(t2.to_string())
