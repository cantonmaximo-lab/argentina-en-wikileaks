import pandas as pd,json
B='datos/etapa1/'
c=pd.read_csv(B+'retratos_codificacion_v2.csv'); s=pd.read_csv(B+'retratos_v2_resumen.csv')
print(c.tono.value_counts().to_dict(), c.voz.value_counts().to_dict(), c.ok.value_counts().to_dict())
c=c[c.ok==1]; c['tono']=c.tono.astype(str)
TR={'C':'Confrontativo','P':'Pragmático o moderado','K':'Competente','I':'Incompetente','D':'Poderoso o influyente','W':'Débil o vulnerable','U':'Popular','N':'Impopular','A':'Cercano a EE.UU.','H':'Hostil o distante con EE.UU.','O':'Opaco o corrupto','R':'Rígido o ideológico'}
VZ={'E':'la embajada','T':'un tercero citado','F':'la propia figura'}
d=json.load(open('data.json'))
out={}
for _,r in s.iterrows():
    g=c[c.figura==r.figura]; assert len(g)==r.n,(r.figura,len(g),r.n)
    tr=sorted([(TR[k[2:]],round(r[k]*100)) for k in s.columns if k.startswith('r_') and r[k]>0],key=lambda x:-x[1])[:3]
    ex=[]
    for t in ['-','+']:
        h=g[g.tono==t].copy(); h['p']=(h.voz!='E').astype(int); h=h.sort_values(['p','uid'])
        if len(h): x=h.iloc[0]; ex.append({'t':t,'id':x.ref_id,'y':int(x.anio),'o':x.origin,'src':VZ[x.voz],'s':' '.join(str(x.oracion).split())})
    vz=g.voz.value_counts()
    out[r.figura]=dict(nall=int(r.n),univ=int(r.universo),nE=int(vz.get('E',0)),nT=int(vz.get('T',0)),nF=int(vz.get('F',0)),
      neutral=int((g.tono=='0').sum()),neg=round(r.neg*100,1),neg_lo=round(r.neg_lo*100),neg_hi=round(r.neg_hi*100),
      pos=round(r.pos*100,1),pos_lo=round(r.pos_lo*100),pos_hi=round(r.pos_hi*100),tr=tr,ex=ex)
n=0
for e in d['ret2']:
    for k in ['nall','nE','nT','nF','neutral','pos','neg','bal','tr','ex','univ','neg_lo','neg_hi','pos_lo','pos_hi']: e.pop(k,None)
    if e['f'] in out: e.update(out[e['f']]); n+=1
for f in out:
    if not any(e['f']==f for e in d['ret2']): print('FALTA',f)
print('actualizadas',n, 'total n',sum(v['nall'] for v in out.values()))
json.dump(d,open('data.json','w'),ensure_ascii=False,allow_nan=False)
print(json.dumps(out['Guillermo Moreno'],ensure_ascii=False)[:900])
