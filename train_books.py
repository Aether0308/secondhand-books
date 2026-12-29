"""Run in site after downloading goodbooks-10k books.csv and ratings.csv to ../../work."""
import csv,json,random
from pathlib import Path
import pandas as pd
import numpy as np

base=Path('../../work')
ids={}
rows=[]
seen=set()
for r in csv.DictReader(open(base/'books.csv',encoding='utf-8-sig')):
    old=r['isbn'].zfill(10).upper()
    if not r['isbn'] or len(old)!=10 or not old[:9].isdigit() or old[-1] not in '0123456789X': continue
    if sum((10-i)*int(x) for i,x in enumerate(old[:9]))+(10 if old[-1]=='X' else int(old[-1])) not in range(0,600,11): continue
    stem='978'+old[:9]
    isbn=stem+str(-sum(int(x)*(1+2*(i%2)) for i,x in enumerate(stem))%10)
    if str(int(float(r['isbn13'] or 0)))[:11]!=isbn[:11]: continue
    title=r['title'].strip()
    if len(isbn)!=13 or not isbn.startswith(('978','979')) or sum(int(x)*(1+2*(i%2)) for i,x in enumerate(isbn))%10: continue
    if title.casefold() in seen or isbn in ids.values(): continue
    seen.add(title.casefold())
    ids[int(r['book_id'])]=isbn
    rows.append([isbn,title,r['authors']])
    if len(ids)==1000: break
assert len(ids)==1000
df=pd.read_csv(base/'ratings.csv')
df=df[df.book_id.isin(ids)&(df.rating>=4)]
idx={b:i for i,b in enumerate(ids)}
X=np.zeros((df.user_id.max()+1,1000),np.float32)
X[df.user_id,df.book_id.map(idx)]=1
rng=random.Random(308)
test=[]
for u in np.where(X.sum(1)>=6)[0]:
    if rng.random()<.1:
        j=rng.choice(np.flatnonzero(X[u]))
        X[u,j]=0
        test.append((u,j))
M=X.T@X
counts=M.diagonal().copy()
sim=M/np.sqrt(np.maximum(counts[:,None]*counts,1))
np.fill_diagonal(sim,0)
sim[M<10]=0
top=np.argsort(-sim,axis=1)[:,:40]
weights=np.zeros_like(sim)
links={}
for i,js in enumerate(top):
    weights[i,js]=np.rint(sim[i,js]*10000)/10000
    links[rows[i][0]]={rows[j][0]:[round(float(sim[i,j]),4),int(M[i,j])] for j in js if sim[i,j]>0}
u,j=np.array(test).T
A=X[u]
def hits(scores):
    scores[A>0]=-1
    return int((np.argsort(-scores,axis=1,kind='stable')[:,:5]==j[:,None]).any(axis=1).sum())
stats=[int(X.sum()),int((X.sum(1)>0).sum()),len(test),hits(A@weights),hits(np.tile(counts,(len(u),1)))]
print(stats,flush=True)
Path('neighbors.json').write_text(json.dumps([rows,links,stats],ensure_ascii=False),encoding='utf8')
