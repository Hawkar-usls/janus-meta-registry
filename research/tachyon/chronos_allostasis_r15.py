import hashlib,json,os,random,resource,sqlite3,statistics,subprocess,sys,tempfile,time
H,W,CAP=8,32,48

def model(seed,rev=1):
    r=random.Random(seed*100+rev)
    return [[[r.randrange(1,32) for _ in range(3)] for _ in range(W)] for _ in range(H)], [r.randrange(32) for _ in range(W)]
def digest(m): return hashlib.sha256(json.dumps(m,separators=(',',':')).encode()).hexdigest()
def nxt(x,a): return max(0,min(W-1,x+a-1))
def dense(m):
    v=m[1][:]
    for layer in reversed(m[0]): v=[min(layer[x][a]+v[nxt(x,a)] for a in range(3)) for x in range(W)]
    return v

def sparse(m,qs):
    from functools import lru_cache
    edges=0
    @lru_cache(None)
    def f(t,x):
        nonlocal edges
        if t==H:return m[1][x]
        edges+=3
        return min(m[0][t][x][a]+f(t+1,nxt(x,a)) for a in range(3))
    return {x:f(0,x) for x in qs},edges

def open_db(path):
    c=sqlite3.connect(path);c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA synchronous=FULL');c.execute('PRAGMA foreign_keys=ON');return c

def init(path):
    c=open_db(path)
    c.executescript('CREATE TABLE models(id TEXT PRIMARY KEY,digest TEXT NOT NULL); CREATE TABLE cache(id TEXT REFERENCES models(id) ON DELETE CASCADE,x INT,v INT,stamp INT,PRIMARY KEY(id,x)); CREATE TABLE clock(n INT); INSERT INTO clock VALUES(0);');c.close()

def register(c,id,m):
    sig=digest(m); old=c.execute('SELECT digest FROM models WHERE id=?',(id,)).fetchone()
    if old and old[0]!=sig:c.execute('DELETE FROM models WHERE id=?',(id,))
    c.execute('INSERT OR IGNORE INTO models VALUES(?,?)',(id,sig))

def request(path,id,m,qs,method):
    c=open_db(path)
    try:
        with c:
            c.execute('BEGIN IMMEDIATE');register(c,id,m)
            c.execute('UPDATE clock SET n=n+1');stamp=c.execute('SELECT n FROM clock').fetchone()[0]
            hit=dict(c.execute('SELECT x,v FROM cache WHERE id=?',(id,)));missing=sorted(set(qs)-hit.keys());n=len(missing)
            # Cheap cardinality bound, no dependency traversal. Counts transition upper bound only.
            estimate=3*sum(min(W,n*(2*t+1)) for t in range(H));route='HIT';edges=0;new={}
            if n:
                route='SPARSE' if method=='adaptive' and estimate < 3*H*W else 'DENSE'
                if route=='SPARSE':new,edges=sparse(m,missing)
                else:new=dict(enumerate(dense(m)));edges=3*H*W
            assert edges<=estimate if route=='SPARSE' else True
            hit.update(new);out=[hit[x] for x in qs]
            c.executemany('INSERT OR REPLACE INTO cache VALUES(?,?,?,?)',[(id,x,v,stamp) for x,v in new.items()]);c.executemany('UPDATE cache SET stamp=? WHERE id=? AND x=?',[(stamp,id,x) for x in set(qs)])
            excess=max(0,c.execute('SELECT COUNT(*) FROM cache').fetchone()[0]-CAP)
            c.execute('DELETE FROM cache WHERE rowid IN (SELECT rowid FROM cache ORDER BY stamp,rowid LIMIT ?)',(excess,))
        return out,edges,route,excess,estimate
    finally:c.close()

def workload(seed,kind):
    b=seed%W
    return [[b] if kind=='repeat' else [b,(b+i)%W] if kind=='overlap' else list(range(W)) if kind=='dense' else [(b+7*i)%W] for i in range(8)]

def worker(method,kind):
    rows=[];exact=edges=evictions=0;routes={};estimates=0;sizes=[]
    for seed in range(401,413):
        m=model(seed);q=workload(seed,kind);ref=dense(m)
        with tempfile.TemporaryDirectory() as d:
            p=d+'/db';init(p);a=time.perf_counter_ns();b=time.process_time_ns()
            results=[request(p,'a',m,x,method) for x in q]
            rows.append((time.perf_counter_ns()-a,time.process_time_ns()-b));sizes.append(os.path.getsize(p))
            for x,(v,e,r,ev,est) in zip(q,results):
                assert v==[ref[i] for i in x];exact+=len(x);edges+=e;evictions+=ev;routes[r]=routes.get(r,0)+1;estimates+=int(r=='SPARSE')
    return dict(exact=exact,edges=edges,evictions=evictions,routes=routes,sparse_bound_pass=estimates,median_wall_ms=round(statistics.median(x[0] for x in rows)/1e6,3),median_cpu_ms=round(statistics.median(x[1] for x in rows)/1e6,3),max_db_bytes=max(sizes),process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def crash(p):
    c=open_db(p);c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM models WHERE id="a"');os._exit(23)

def contract():
    with tempfile.TemporaryDirectory() as d:
        p=d+'/db';init(p);m=model(10);n=model(11);request(p,'a',m,[0],'adaptive');request(p,'b',n,[0],'adaptive')
        rc=subprocess.run([sys.executable,__file__,'crash',p]).returncode;assert rc==23
        c=open_db(p);assert c.execute('SELECT v FROM cache WHERE id="a" AND x=0').fetchone()[0]==dense(m)[0];c.close()
        changed=model(10,2);v,*_=request(p,'a',changed,[0],'adaptive');assert v==[dense(changed)[0]]
        c=open_db(p)
        with c:c.execute('DELETE FROM models WHERE id="a"')
        assert c.execute('SELECT COUNT(*) FROM cache WHERE id="a"').fetchone()[0]==0
        assert c.execute('SELECT v FROM cache WHERE id="b" AND x=0').fetchone()[0]==dense(n)[0];c.close()
        request(p,'c',m,list(range(W)),'dense');_,_,_,ev,_=request(p,'d',n,list(range(W)),'dense');assert ev>0
        c=open_db(p);assert c.execute('SELECT COUNT(*) FROM cache').fetchone()[0]<=CAP;assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok';c.close()
        return dict(crash_rollback='PASS',version_change='PASS',revocation='PASS',independent_retention='PASS',capacity_evictions=ev,integrity='PASS')

def run():
    results={}
    for k in ['repeat','overlap','dense','shift']:
        results[k]={}
        for method in ['warm_dense','adaptive']:
            results[k][method]=json.loads(subprocess.check_output([sys.executable,__file__,'worker',method,k]))
    return dict(results=results,contract=contract(),scope='Linux process RSS high-water mark includes interpreter; timings eight requests incl reopen/hash/read/write/commit/close, exclude model generation, DB creation and reference; 12 internal seeds, single timing per seed, fixed method order; no independent exam or power-loss test')
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='crash':crash(sys.argv[2])
    elif len(sys.argv)>1 and sys.argv[1]=='worker':print(json.dumps(worker(*sys.argv[2:])))
    else:print(json.dumps(run(),indent=2))
