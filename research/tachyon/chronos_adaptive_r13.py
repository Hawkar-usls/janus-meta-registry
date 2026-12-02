import functools, hashlib, json, random, statistics, time, tracemalloc
H,W,A=10,40,3

def model(seed):
    r=random.Random(seed)
    return tuple(tuple(tuple(r.randrange(1,31) for _ in range(A)) for _ in range(W)) for _ in range(H)),tuple(r.randrange(0,40) for _ in range(W))

def target(x,a): return max(0,min(W-1,x+a-1))

def dense(m,queries):
    costs,terminal=m; v=list(terminal); edges=0
    for layer in reversed(costs):
        v=[min(layer[x][a]+v[target(x,a)] for a in range(A)) for x in range(W)]; edges+=W*A
    return [v[x] for x in queries],{'edges':edges}

def adaptive(m,queries,pruning=True):
    costs,terminal=m; lower=[0]*(H+1); lower[H]=min(terminal)
    for t in range(H-1,-1,-1): lower[t]=lower[t+1]+min(min(row) for row in costs[t])
    edges=cuts=0
    @functools.lru_cache(None)
    def solve(t,x):
        nonlocal edges,cuts
        if t==H:return terminal[x]
        best=float('inf')
        for a in sorted(range(A),key=lambda a:costs[t][x][a]):
            edges+=1
            if pruning and costs[t][x][a]+lower[t+1]>=best:
                cuts+=1;continue
            best=min(best,costs[t][x][a]+solve(t+1,target(x,a)))
        return best
    out=[solve(0,x) for x in queries]; info=solve.cache_info()
    return out,{'edges':edges,'cuts':cuts,'hits':info.hits,'misses':info.misses}

def route(m,queries):
    # Policy frozen before evaluation: only query count and reachable-state upper bound.
    bound=sum(min(W,len(set(queries))*(2*t+1)) for t in range(H))
    method=adaptive if bound < .65*H*W else dense
    v,s=method(m,queries);return v,dict(s,route=method.__name__)

def workload(seed,kind):
    r=random.Random(seed+100000)
    return {'single':[r.randrange(W)],'repeat':[seed%W]*40,'dense':list(range(W))}[kind]

def measure(fn,m,q):
    wall=[];cpu=[]
    for _ in range(5):
        a=time.perf_counter_ns();b=time.process_time_ns();fn(m,q);cpu.append(time.process_time_ns()-b);wall.append(time.perf_counter_ns()-a)
    tracemalloc.start();fn(m,q);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    return statistics.median(wall),statistics.median(cpu),peak

def ancestry(nodes,root,cutoff):
    active=set();done=set()
    def visit(k):
        if k in active or k not in nodes:return False
        if k in done:return True
        e,a,deps=nodes[k]
        if not isinstance(e,int) or not isinstance(a,int) or not e<=a<=cutoff:return False
        active.add(k)
        if not all(visit(d) for d in deps):return False
        active.remove(k);done.add(k);return True
    return visit(root)

def loop(f,x,budget):
    seen=set()
    for _ in range(budget):
        if x in seen:return 'CYCLE'
        seen.add(x);y=f[x]
        if y==x:return 'FIXED'
        x=y
    return 'BUDGET'

def run():
    report={}; matches=cuts=hits=0; model_keys=set()
    for kind in ('single','repeat','dense'):
        rows={k:[] for k in ('dense','adaptive','unpruned','router')}; regrets=0; choices={}
        for seed in range(201,217):
            m=model(seed);q=workload(seed,kind);model_keys.add(hashlib.sha256(repr(m).encode()).hexdigest())
            ref,ds=dense(m,q);av,ast=adaptive(m,q);uv,ust=adaptive(m,q,False);rv,rst=route(m,q)
            assert ref==av==uv==rv;matches+=len(q);cuts+=ast['cuts'];hits+=ast['hits']
            funcs={'dense':(dense,ds),'adaptive':(adaptive,ast),'unpruned':(lambda m,q:adaptive(m,q,False),ust),'router':(route,rst)}
            times={}
            for k,(fn,s) in funcs.items():
                w,c,p=measure(fn,m,q);rows[k].append((w,c,p,s['edges']));times[k]=w
            chosen=rst['route'];choices[chosen]=choices.get(chosen,0)+1
            regrets+=times[chosen]>times['dense' if chosen=='adaptive' else 'adaptive']
        report[kind]={'methods':{k:{'median_wall_us':round(statistics.median(x[0] for x in v)/1000,3),'median_cpu_us':round(statistics.median(x[1] for x in v)/1000,3),'median_tracemalloc_peak_bytes':statistics.median(x[2] for x in v),'total_edges':sum(x[3] for x in v)} for k,v in rows.items()},'router_choices':choices,'router_chose_slower':regrets}
    clean=0;blocked=0
    for i in range(24):
        n={'p':(0,1,[]),'good':(1,2,['p']),'future':(4,4,[]),'derived':(1,2,['future']),'late':(1,4,[]),'nested':(1,2,['derived']),'cycle':(1,2,['cycle']),'missing':(1,2,['absent']),'invalid':(3,2,[])}
        assert ancestry(n,'good',3);clean+=1
        for k in ('future','derived','late','nested','cycle','missing','invalid'):
            assert not ancestry(n,k,3);blocked+=1
    loops={}
    for code in range(27):
        f=(code%3,code//3%3,code//9%3)
        for x in range(3):
            k=loop(f,x,4);loops[k]=loops.get(k,0)+1
    assert loops=={'FIXED':51,'CYCLE':30};assert loop((1,2,2),0,1)=='BUDGET'
    return {'workloads':report,'exact_query_matches':matches,'distinct_models':len(model_keys),'pruned_edges':cuts,'memo_hits':hits,'loop':loops,'budget_stop_test':'PASS','causal':{'clean':clean,'blocked':blocked,'note':'24 repetitions of same 7 structural patterns; no forged provenance detection'},'scope':'synthetic deterministic known-cost model, cache scoped to a single immutable model invocation; no native or independent exam; timings local and not portable; tracemalloc Python allocations not RSS; router heuristic not learned'}
if __name__=='__main__': print(json.dumps(run(),indent=2))
