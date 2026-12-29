import json
from functools import lru_cache
from pathlib import Path
import re
from reading import weight
from collections import defaultdict

@lru_cache(maxsize=1)
def model():
    return json.loads(Path(__file__).with_name("neighbors.json").read_text(encoding="utf8"))

def seed(cur):
    for i,(isbn,title,author) in enumerate(model()[0]):
        price=300+i%41*10
        cur.execute("INSERT INTO books VALUES (?,?,?,?,?)",(isbn,title,author,"國際讀物",price))
        cur.execute("INSERT INTO listings VALUES (?,?,?,?,?,?)",
                    (f"G{i:04}",isbn,"U01" if i%2 else "U02",price//2,"九成新","販售中"))

def terms(book):
    title=book["title"].lower()
    pairs=set(re.findall(r"(?=([\u4e00-\u9fff]{2}))",title))
    return pairs | (set(re.findall("[a-z]{3,}",title))-{"the","and","for"})

def rank(profile,base,listings,books,history):
    links=model()[1]
    by={b["isbn"]:b for b in books}
    signals=defaultdict(float)
    why={}
    def add(key,score,label):
        if score>0:
            signals[key]+=score
            if score>why.get(key,(0,''))[0]:
                why[key]=(score,label)
    sources=[(k,1.4,"購買") for k in sorted(profile["bought"])]
    for i,k in enumerate(list(history)[:30]):
        if k in profile["bought"]: continue
        multiplier=weight(history[k]) if isinstance(history,dict) else 1
        sources.append((k,.8**i*multiplier,"瀏覽"))
    # Recompute a smoothed, recency-weighted category profile on each event.
    preference=defaultdict(float)
    for k,w,_ in sources:
        if k in by and by[k]["category"] not in ("國際讀物","靜宜教材"):
            preference[by[k]["category"]]+=w
    if len(history)>=2:
        total=sum(preference.values())+2
        for j,b in by.items():
            mass=preference.get(b["category"],0)
            if mass:
                add(j,10*mass/total,"個人類別偏好 · "+b["category"])
    features={k:terms(b) for k,b in by.items()}
    for k,w,action in sources:
        if k not in by: continue
        src=by[k]
        label=action+"《"+src["title"]+"》"
        for j,(s,n) in links.get(k,{}).items():
            add(j,w*80*s,f"{label} · 協同過濾 {s:.3f}（{n:,} 人都給高分）")
        for j,b in by.items():
            if k==j: continue
            same=b["category"]==src["category"]!="國際讀物"
            author=b["author"]==src["author"] and bool(b["author"])
            t=features[k]&features[j]
            similarity=len(t)/len(features[k]|features[j]) if t else 0
            add(j,w*(12*same+16*author+22*similarity),label+" · "+"、".join(
                x for x in ["同類別" if same else "", "同作者" if author else "", "書名相近" if t else ""] if x))
    rows={r["isbn"]:r for r in base}
    for r in sorted(listings,key=lambda x:(x["price"],x["listing_id"])):
        k=r["isbn"]
        if k in signals and k not in profile["excluded"] and r["seller_id"]!=profile["user_id"] and r.get("status","販售中")=="販售中":
            rows.setdefault(k,dict(r,value=0,reasons=[]))
    result=[]
    for k,r in rows.items():
        extra=round(signals[k],1)
        reasons=list(r["reasons"])
        if extra:
            reasons.append(f"興趣 +{extra}｜主要依據為"+why[k][1])
        if extra or r["value"]:
            result.append(dict(r,value=round(r["value"]+extra,1),reasons=reasons))
    return sorted(result,key=lambda r:(-r["value"],r["price"],r["isbn"]))

