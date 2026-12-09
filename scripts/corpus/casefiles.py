import pandas as pd,re,json,os
src=open('tmp/exc.py').read().split('out=[]')[0]; ns={}; exec(src,ns); sentence_case=ns['sentence_case']
a=pd.read_csv('datos/cables_argentina_2000_2010.csv.gz').set_index('ref_id')
ids=pd.read_csv('datos/casos_tematicos.csv')
def cl(s):
    s=str(s).upper()
    return 'Secreto//NOFORN' if 'SECRET' in s and 'NOFORN' in s else 'Secreto' if 'SECRET' in s else 'Confidencial//NOFORN' if 'CONFIDENTIAL' in s and 'NOFORN' in s else 'Confidencial' if 'CONFIDENTIAL' in s else 'No clasificado (uso oficial)' if 'OFFICIAL USE' in s else 'No clasificado'
def txt(b):
    b=str(b); m=re.search(r'(?m)^\s*SUBJECT:',b); b=b[m.end():] if m else b
    b=re.sub(r'¶','',b); b=re.sub(r'-\n\s*','',b); b=re.sub(r'[ \t]+',' ',b); b=re.sub(r'\s*\n\s*\n\s*','\n\n',b); b=re.sub(r'(?<!\n)\n(?!\n)',' ',b)
    return b.strip()
os.makedirs('casos',exist_ok=True)
tot=0
for k,g in ids.groupby('caso'):
    rows=[]
    for i in g.ref_id:
        r=a.loc[i]
        rows.append([i,r.fecha,r.origin,sentence_case(str(r.subject)) if r.subject==r.subject else '',cl(r.classification),txt(r.body)])
    rows.sort(key=lambda x:x[1])
    s=json.dumps(rows,ensure_ascii=False); open(f'casos/{k}.json','w').write(s); tot+=len(s); print(k,len(rows),round(len(s)/1e6,2),'MB')
print('total',round(tot/1e6,1))
