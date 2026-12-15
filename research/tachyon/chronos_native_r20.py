import collections, hashlib, json, os, platform, queue, random, resource, sqlite3, statistics, subprocess, sys, tempfile, threading, time
N,CAP,STEPS,CHUNK,T=64,16,12000,128,96
MODES=('demand','reflex','symbiosis')
FAMILIES=('stride','motif','random','shift')
def kernel(k,start,end,v):
    for i in range(start,end): v=((v^i)*1664525+1013904223)&0xffffffff
    return v

def workload(seed,kind):
    r=random.Random(seed);x=seed%N;out=[]
    for i in range(T):
        if kind=='stride':x=(x+1)%N
        elif kind=='motif':x=(x+[1,3,7][i%3])%N
        elif kind=='random' or i>=T//2:x=r.randrange(N)
        else:x=(x+1)%N
        out.append((x,r.choice((.001,.002,.004))))
    return out

class Predictor:
    def __init__(self,mode):
        self.mode=mode;self.prev=None;self.ds=[];self.streak=0;self.ctx={};self.skips=0;self.lookups=0
    def observe(self,x):
        if self.mode=='demand':return None
        if self.prev is None:self.prev=x;return None
        d=(x-self.prev)%N;self.prev=x
        self.streak=self.streak+1 if self.ds and self.ds[-1]==d else 1
        awake=self.streak>=4
        if self.mode=='symbiosis' and len(self.ds)==2:
            if awake:self.skips+=1
            else:
                old=self.ctx.get(tuple(self.ds));self.ctx[tuple(self.ds)]=(d,old[1]+1 if old and old[0]==d else 1)
        self.ds=(self.ds+[d])[-2:]
        if awake:return (x+d)%N
        if self.mode=='symbiosis' and len(self.ds)==2:
            self.lookups+=1;e=self.ctx.get(tuple(self.ds))
            if e and e[1]>=2:return (x+e[0])%N
        return None

def trial(mode,kind,seed):
    xs=workload(seed,kind);ref={k:kernel(k,0,STEPS,k+1) for k in range(N)};q=queue.Queue();cache=collections.OrderedDict();p=Predictor(mode)
    waits=[];jit=[];fg=spec=useful=waste=exact=jobs=0;job=None;target=None
    def producer():
        deadline=time.perf_counter()
        for x,gap in xs:
            deadline+=gap;time.sleep(max(0,deadline-time.perf_counter()));now=time.perf_counter_ns();q.put((x,now));jit.append(max(0,now/1e9-deadline))
        q.put(None)
    start=time.perf_counter_ns();cpu=time.process_time_ns();th=threading.Thread(target=producer);th.start()
    while True:
        try: item=q.get_nowait()
        except queue.Empty:
            if target is not None and target not in cache and (job is None or job[1]<STEPS):
                if job is None:job=(target,0,target+1);jobs+=1
                k,j,v=job;end=min(STEPS,j+CHUNK);job=(k,end,kernel(k,j,end,v));spec+=end-j
                time.sleep(0) # yield to producer; foreground checked at every chunk
                continue
            item=q.get()
        if item is None:
            if job:waste+=job[1]
            break
        x,arrival=item
        if x in cache:
            v=cache.pop(x)
            if job:waste+=job[1]
        elif job and job[0]==x:
            useful+=job[1];fg+=STEPS-job[1];v=kernel(x,job[1],STEPS,job[2])
        else:
            if job:waste+=job[1]
            fg+=STEPS;v=kernel(x,0,STEPS,x+1)
        job=None;assert v==ref[x];exact+=1;cache[x]=v
        if len(cache)>CAP:cache.popitem(last=False)
        target=p.observe(x);waits.append((time.perf_counter_ns()-arrival)/1e6)
    th.join();wall=(time.perf_counter_ns()-start)/1e6;cpu=(time.process_time_ns()-cpu)/1e6
    assert spec==useful+waste
    return dict(exact=exact,foreground=fg,spec=spec,useful=useful,waste=waste,jobs=jobs,skip_updates=p.skips,context_lookups=p.lookups,wall_ms=wall,cpu_ms=cpu,p50_ms=statistics.median(waits),p95_ms=sorted(waits)[int(.95*(len(waits)-1))],enqueue_jitter_max_ms=max(jit)*1000,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def memory_contract():
    with tempfile.TemporaryDirectory() as d:
        path=d+'/memory.db';sig=hashlib.sha256(b'kernel-v1-context-v1').hexdigest();c=sqlite3.connect(path);c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA synchronous=FULL');c.execute('CREATE TABLE memory(sig TEXT PRIMARY KEY, payload TEXT NOT NULL)');p=Predictor('symbiosis')
        for x,_ in workload(7,'motif'):p.observe(x)
        payload=json.dumps([[list(k),list(v)] for k,v in p.ctx.items()]);
        with c:c.execute('INSERT INTO memory VALUES(?,?)',(sig,payload))
        c.close();c=sqlite3.connect(path);raw=c.execute('SELECT payload FROM memory WHERE sig=?',(sig,)).fetchone()[0];assert {tuple(k):tuple(v) for k,v in json.loads(raw)}==p.ctx
        assert c.execute('SELECT payload FROM memory WHERE sig=?',('wrong',)).fetchone() is None
        with c:c.execute('DELETE FROM memory WHERE sig=?',(sig,))
        assert c.execute('SELECT COUNT(*) FROM memory').fetchone()[0]==0;c.close()
        return {'roundtrip':'PASS','version_miss':'PASS','delete':'PASS','entries':len(p.ctx),'scope':'separate SQLite test, not benchmark path, no tombstone or crash test'}

def prefix_contract():
    n=0
    for kind in FAMILIES:
        for seed in range(20,26):
            xs=[x for x,_ in workload(seed,kind)];alt=xs[:48]+[(x+19)%N for x in xs[48:]]
            def predict(seq):
                p=Predictor('symbiosis');return [p.observe(x) for x in seq]
            assert predict(xs)[:48]==predict(alt)[:48];n+=1
    return n

def run():
    rows=[]
    for seed in (101,102,103):
        for kind in FAMILIES:
            modes=list(MODES);random.Random(seed+FAMILIES.index(kind)).shuffle(modes)
            for mode in modes:
                r=json.loads(subprocess.check_output([sys.executable,__file__,'trial',mode,kind,str(seed)]));rows.append(dict(seed=seed,kind=kind,mode=mode,**r))
    agg={}
    for kind in FAMILIES:
        agg[kind]={}
        for mode in MODES:
            rr=[r for r in rows if r['kind']==kind and r['mode']==mode];agg[kind][mode]={**{k:sum(r[k] for r in rr) for k in ('exact','foreground','spec','useful','waste','jobs','skip_updates','context_lookups')},**{k:statistics.median(r[k] for r in rr) for k in ('wall_ms','cpu_ms','p50_ms','p95_ms','enqueue_jitter_max_ms','rss_kib')}}
    return dict(rows=rows,aggregate=agg,prefix_checks=prefix_contract(),memory=memory_contract(),environment=dict(python=platform.python_version(),platform=platform.system(),machine=platform.machine(),energy_meter='NOT_MEASURED'),scope='Synthetic timed request producer with actual thread, cooperative single-worker idle scheduling, no future request or gap length exposed to predictor; latency from actual enqueue, jitter measured separately; wall/CPU include producer, queue, predictor, speculative work and join, exclude generation/reference and subprocess startup; RSS high-water per subprocess; median of 3 trials per family, not independent; no native JANUS or real workload trace')
if __name__=='__main__':
    if len(sys.argv)>1:print(json.dumps(trial(sys.argv[2],sys.argv[3],int(sys.argv[4]))))
    else:print(json.dumps(run(),indent=2))
