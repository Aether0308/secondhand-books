"""Per-account, bounded recent books. No user IDs in portable backups."""
import json
import time
from market import connection

def load(path,uid):
    with connection(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reader_log'").fetchone():
            return {}
        return {r[0]:[r[1],r[2]] for r in db.execute(
            "SELECT isbn,visits,seconds FROM reader_log WHERE user_id=? ORDER BY seq DESC LIMIT 100",(uid,))}

def update(path,uid,k=None,seconds=None,replace=None):
    with connection(path,True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS reader_log(
          seq INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
          isbn TEXT NOT NULL REFERENCES books(isbn) ON DELETE CASCADE,visits INTEGER NOT NULL,
          seconds INTEGER NOT NULL, UNIQUE(user_id,isbn))""")
        if replace is not None:
            db.execute("DELETE FROM reader_log WHERE user_id=?",(uid,))
            db.executemany("INSERT INTO reader_log(user_id,isbn,visits,seconds) VALUES(?,?,?,?)",
                           [(uid,i,*v) for i,v in reversed(list(replace.items()))])
        elif seconds is not None:
            db.execute("UPDATE reader_log SET seconds=min(36000,seconds+?) WHERE user_id=? AND isbn=?",(seconds,uid,k))
        else:
            prev=db.execute("SELECT visits,seconds FROM reader_log WHERE user_id=? AND isbn=?",(uid,k)).fetchone()
            n,t=prev or (0,0)
            db.execute("INSERT OR REPLACE INTO reader_log(user_id,isbn,visits,seconds) VALUES(?,?,?,?)",(uid,k,min(n+1,9999),t))
            db.execute("DELETE FROM reader_log WHERE user_id=? AND seq NOT IN (SELECT seq FROM reader_log WHERE user_id=? ORDER BY seq DESC LIMIT 100)",(uid,uid))
    return load(path,uid)

def restore(raw,allowed):
    if len(raw)>32768: raise ValueError()
    data=json.loads(raw)
    if not isinstance(data,dict) or not 1<=len(data)<=100: raise ValueError()
    for k,v in data.items():
        if k not in allowed or not isinstance(v,list) or len(v)!=2 or any(type(i)!=int for i in v) or not(1<=v[0]<=9999 and 0<=v[1]<=36000):
            raise ValueError()
    return data

def weight(pair):
    n,t=pair
    return 1+min(3,n-1)*.1+min(t//30,3)*.05

def finish(state,key):
    start=state.pop(key+"_start",None)
    if start is None: return
    k=state.get(key+"_detail")
    seconds=min(120,max(0,int(time.monotonic()-start)))
    if not seconds or k not in state[key]: return
    if state.get(key+"_db"):
        state[key]=update(*state[key+"_db"],k,seconds)
    else:
        state[key][k][1]=min(36000,state[key][k][1]+seconds)

