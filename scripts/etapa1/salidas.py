import sys; sys.path.insert(0,'scripts')
import pandas as pd, numpy as np, networkx as nx, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
O='salida/'; F='salida/figuras/'
import os; os.makedirs(F,exist_ok=True)
plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False})
TEMAS={'Política interna':['PGOV','PINR','KDEM'],'Relaciones exteriores':['PREL','UNGA','UNSC','OVIP'],'Economía y finanzas':['ECON','EFIN','EINV','ETRD','ECIN','EIND'],
 'Energía':['ENRG','EPET','EMIN','TRGY'],'Terrorismo':['PTER','KTFN'],'Narcotráfico y crimen':['SNAR','KCRM','KCOR','KTIP'],'Derechos humanos y justicia':['PHUM','KJUS'],
 'Defensa':['MARR','MASS','MOPS'],'Nuclear':['KNNP','MNUC','IAEA','PARM'],'Agro':['EAGR'],'Trabajo':['ELAB']}
def temas(tags):
    t=set(str(tags).split()); return [k for k,v in TEMAS.items() if t & set(v)]
# ---------- Interlocutores
x=pd.read_csv(O+'interlocutores_crudo.csv')
x['periodo']=pd.cut(x.anio,[2002,2005,2007,2010],labels=['2003-2005','2006-2007','2008-2010'])
rp=x.pivot_table(index='rol',columns='periodo',values='ref_id',aggfunc='size',fill_value=0,observed=False)
rp['total']=rp.sum(1); rp=rp.sort_values('total',ascending=False); rp.to_csv(O+'interlocutores_rol_periodo.csv'); print(rp)
OFFMAP={'ambassador':'Embajador/a','charge':'Encargado/a de negocios','dcm':'Jefe/a adjunto/a (DCM)','deputy chief of mission':'Jefe/a adjunto/a (DCM)'}
x['lado_eeuu']=x.funcionario_eeuu.fillna('').map(lambda s: OFFMAP.get(s, 'Sección política' if s.startswith('pol') else 'Sección económica' if s.startswith('econ') else 'Otros funcionarios'))
ou=pd.crosstab(x.rol,x.lado_eeuu); ou.to_csv(O+'interlocutores_rol_funcionario.csv'); print(ou)
fg=x.figura.value_counts(); fg.to_csv(O+'interlocutores_figuras_publicas.csv'); 
# red rol <-> tema
e=[]
for r in x.itertuples():
    for t in temas(r.tags): e.append((r.rol,t))
E=pd.DataFrame(e,columns=['rol','tema']).value_counts().reset_index(name='peso')
E=E[E.rol!='Sin rol identificable']; E.to_csv(O+'red_interlocutores_rol_tema.csv',index=False)
G=nx.Graph()
for r in E[E.peso>=3].itertuples(): G.add_edge('R:'+r.rol,'T:'+r.tema,weight=r.peso)
roles=[n for n in G if n.startswith('R:')]; tems=[n for n in G if n.startswith('T:')]
pos=nx.bipartite_layout(G,roles,align='vertical',scale=1)
rs=sorted(roles,key=lambda n:-G.degree(n,weight='weight')); ts=sorted(tems,key=lambda n:-G.degree(n,weight='weight'))
for i,n in enumerate(rs): pos[n]=np.array([-1,1-2*i/max(1,len(rs)-1)])
for i,n in enumerate(ts): pos[n]=np.array([1,1-2*i/max(1,len(ts)-1)])
fig,ax=plt.subplots(figsize=(9,7))
w=np.array([G[u][v]['weight'] for u,v in G.edges()])
nx.draw_networkx_edges(G,pos,width=0.3+w/w.max()*7,alpha=0.35,edge_color='#4a6fa5',ax=ax)
sz=lambda n: 30+G.degree(n,weight='weight')*1.5
nx.draw_networkx_nodes(G,pos,nodelist=rs,node_size=[sz(n) for n in rs],node_color='#c0504d',ax=ax)
nx.draw_networkx_nodes(G,pos,nodelist=ts,node_size=[sz(n) for n in ts],node_color='#4a6fa5',ax=ax)
for n in rs: ax.text(pos[n][0]-0.06,pos[n][1],n[2:],ha='right',va='center')
for n in ts: ax.text(pos[n][0]+0.06,pos[n][1],n[2:],ha='left',va='center')
ax.set_xlim(-2.3,2.1); ax.axis('off')
ax.set_title('Interlocutores de la embajada en Buenos Aires (por rol) y temas de los cables, 2003-2010\nGrosor = cantidad de menciones; solo vínculos con 3 o más',loc='left')
plt.tight_layout(); plt.savefig(F+'red_interlocutores_rol_tema.png',dpi=200); plt.close()
# ---------- Desde afuera
oy=pd.read_csv(O+'afuera_origen_anio.csv')
top=oy.groupby('origin').n_arg.sum().sort_values(ascending=False).head(15).index
pv=oy[oy.origin.isin(top)].pivot_table(index='origin',columns='anio',values='n_arg',fill_value=0).reindex(top)
pv=pv.reindex(columns=range(2000,2011),fill_value=0)
fig,ax=plt.subplots(figsize=(9,5.5)); im=ax.imshow(pv.values,cmap='Blues',aspect='auto')
ax.set_xticks(range(pv.shape[1]),pv.columns); ax.set_yticks(range(len(pv)),[o.replace('Embassy ','Emb. ').replace('Consulate ','Cons. ').replace('Secretary of State','Washington (SecState)') for o in pv.index])
for i in range(pv.shape[0]):
    for j in range(pv.shape[1]):
        v=int(pv.values[i,j])
        if v: ax.text(j,i,v,ha='center',va='center',fontsize=7,color='white' if v>pv.values.max()*0.5 else '#222')
ax.set_title('Cables que hablan de Argentina, por emisor (sin la embajada en Buenos Aires)\n15 emisores con más cables; excluye copias de distribución',loc='left')
plt.tight_layout(); plt.savefig(F+'afuera_emisores_anio.png',dpi=200); plt.close()
# ---------- Secreto por tema
t=pd.read_csv(O+'secreto_por_tag.csv')
sel=t[t.n_arg>=100].sort_values('restr_arg')
fig,ax=plt.subplots(figsize=(7,8))
y=range(len(sel))
ax.hlines(y,sel.restr_global*100,sel.restr_arg*100,color='#bbb')
ax.plot(sel.restr_global*100,y,'o',color='#999',label='Todos los cables 2000-2010')
ax.plot(sel.restr_arg*100,y,'o',color='#c0504d',label='Cables sobre Argentina')
ax.set_yticks(list(y),sel.tagset); ax.set_xlabel('% clasificado (CONFIDENTIAL o SECRET)'); ax.legend(loc='lower right',frameon=False)
ax.set_title('Qué temas se clasifican: Argentina contra el total\nTags con 100 o más cables sobre Argentina',loc='left')
plt.tight_layout(); plt.savefig(F+'secreto_por_tag.png',dpi=200); plt.close()
# ---------- Retratos
R=pd.read_csv(O+'retratos_dimensiones.csv',index_col=0)
R=R[R.oraciones>=150]
dims=['Confrontación','Pragmatismo','Competencia','Incompetencia','Poder y control','Popularidad','Cercanía con EE.UU.']
fig,ax=plt.subplots(figsize=(9,5.5)); im=ax.imshow(R[dims].values,cmap='Reds',aspect='auto')
ax.set_xticks(range(len(dims)),dims,rotation=35,ha='right'); ax.set_yticks(range(len(R)),[f"{i} ({int(n)})" for i,n in zip(R.index,R.oraciones)])
for i in range(R.shape[0]):
    for j,dm in enumerate(dims):
        v=R[dm].iloc[i]
        if v>0: ax.text(j,i,f"{v:.1f}",ha='center',va='center',fontsize=7,color='white' if v>R[dims].values.max()*0.5 else '#222')
ax.set_title('Retratos (exploratorio): % de oraciones que atribuyen cada rasgo\nEntre paréntesis, oraciones que mencionan solo a esa figura. Precisión validada: 65%',loc='left')
plt.tight_layout(); plt.savefig(F+'retratos_dimensiones.png',dpi=200); plt.close()
print('ok')
