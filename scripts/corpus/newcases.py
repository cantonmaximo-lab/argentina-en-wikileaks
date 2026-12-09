import pandas as pd,re,json,random
a=pd.read_csv('datos/cables_argentina_2000_2010.csv.gz',low_memory=False)
a=a[a.relevancia!='solo_destinatario'].copy()
def content(b):
    b=str(b); m=re.search(r'(?m)^\s*SUBJECT:',b); return b[m.end():] if m else b
a['C']=a.body.map(content)
a['PU']=a.C.map(lambda c:[re.sub(r'\s+',' ',x.upper()) for x in re.split(r'\n\s*\n|(?=¶\d)',c) if x.strip()])
AR=re.compile(r'ARGEN-?\s*TIN|BUENOS\s+AIRES|\bGOA\b|KIRCHNER')
SU=a.subject.fillna('').str.upper(); BA=a.origin.str.contains('Buenos Aires',na=False)
a.to_pickle('tmp/base.pkl')
