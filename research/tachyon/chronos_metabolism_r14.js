function run(){
 const assert=(x,m)=>{if(!x)throw Error(m)};
 const H=8,W=32,A=3,LIMIT=320;
 function model(seed,rev=1){return {seed,rev,h:H,w:W,cost:Array.from({length:H},(_,t)=>Array.from({length:W},(_,x)=>Array.from({length:A},(_,a)=>1+((Math.imul(seed+17,2654435761)^Math.imul(t+rev*13,1597334677)^Math.imul(x+7,3812015801)^Math.imul(a+3,2246822519))>>>0)%31))),terminal:Array.from({length:W},(_,x)=>Math.abs(x-(seed+rev)%W)*3)};}
 const next=(x,a)=>Math.max(0,Math.min(W-1,x+a-1));
 const token=m=>JSON.stringify(m);
 function dense(m,q){let v=m.terminal.slice(),edges=0;for(let t=H-1;t>=0;t--){v=Array.from({length:W},(_,x)=>Math.min(...[0,1,2].map(a=>m.cost[t][x][a]+v[next(x,a)])));edges+=W*A;}return {values:q.map(x=>v[x]),edges};}
 class Memory{
  constructor(snapshot){this.versions=new Map(snapshot?.versions||[]);this.entries=new Map(snapshot?.entries||[]);this.evictions=0;}
  register(id,m){const sig=token(m),old=this.versions.get(id);if(old!==undefined&&old!==sig){for(const [k,v] of this.entries)if(v.id===id)this.entries.delete(k);}this.versions.set(id,sig);}
  revoke(id){this.versions.delete(id);let count=0;for(const [k,v] of this.entries)if(v.id===id){this.entries.delete(k);count++;}return count;}
  key(id,t,x){return JSON.stringify([id,t,x]);}
  get(id,t,x){const k=this.key(id,t,x),e=this.entries.get(k);if(!e||!this.versions.has(id)||e.version!==this.versions.get(id))return undefined;return e.value;}
  put(id,t,x,value){const k=this.key(id,t,x);if(this.entries.has(k))this.entries.delete(k);this.entries.set(k,{id,version:this.versions.get(id),value});while(this.entries.size>LIMIT){this.entries.delete(this.entries.keys().next().value);this.evictions++;}}
  dump(){return JSON.stringify({versions:[...this.versions],entries:[...this.entries]});}
 }
 function plan(mem,id,q){let seen=new Set(),probes=0,edges=0;function visit(t,x){const k=mem.key(id,t,x);if(seen.has(k))return;seen.add(k);probes++;if(mem.get(id,t,x)!==undefined||t===H)return;edges+=A;for(let a=0;a<A;a++)visit(t+1,next(x,a));}for(const x of q)visit(0,x);return {edges,probes,visited:seen.size};}
 function solve(mem,id,m,q,budget=Infinity){if(mem.versions.get(id)!==token(m))return {status:"UNREGISTERED",edges:0};const p=plan(mem,id,q);const denseEdges=H*W*A;const strategy=p.edges<denseEdges?"MEMO":"DENSE";const predicted=Math.min(p.edges,denseEdges);if(predicted>budget)return {status:"BUDGET",edges:0,predicted,probes:p.probes};if(strategy==="DENSE"){const r=dense(m,q);return {status:"OK",...r,predicted,probes:p.probes,strategy};}
 let local=new Map(),edges=0,probes=0;function rec(t,x){let k=mem.key(id,t,x);probes++;if(local.has(k))return local.get(k).value;const old=mem.get(id,t,x);if(old!==undefined)return old;let value;if(t===H)value=m.terminal[x];else{edges+=A;value=Math.min(...[0,1,2].map(a=>m.cost[t][x][a]+rec(t+1,next(x,a))));}local.set(k,{t,x,value});return value;}const values=q.map(x=>rec(0,x));assert(edges===predicted,"forecast");for(const v of local.values())mem.put(id,v.t,v.x,v.value);return {status:"OK",values,edges,predicted,probes:probes+p.probes,strategy};}
 const stats={};let exact=0,budgetPass=0,invalid=0,rehydrate=0,unaffected=0,revoked=0,forecast=0,evictions=0;
 for(const kind of ["repeat","overlap","dense","shift"]){const s={requests:0,queries:0,baseline_edges:0,cold_memo_edges:0,adaptive_edges:0,adaptive_probes:0,zero_edge_requests:0,routes:{MEMO:0,DENSE:0},max_snapshot_bytes:0};
 for(let seed=301;seed<=324;seed++){let m=model(seed),mem=new Memory();mem.register("active",m);
 const base=seed%W;
 const qs=Array.from({length:6},(_,i)=>kind==="repeat"?[base]:kind==="overlap"?[base,Math.min(W-1,base+i)]:kind==="dense"?Array.from({length:W},(_,x)=>x):[(base+7*i)%W]);
 for(let i=0;i<qs.length;i++){const q=qs[i],ref=dense(m,q),cold=new Memory();cold.register("active",m);const coldEdges=plan(cold,"active",q).edges;
 const r=solve(mem,"active",m,q);assert(r.status==="OK"&&JSON.stringify(r.values)===JSON.stringify(ref.values),"exact");assert(r.edges===r.predicted,"cost");exact+=q.length;forecast++;
 s.requests++;s.queries+=q.length;s.baseline_edges+=ref.edges;s.cold_memo_edges+=coldEdges;s.adaptive_edges+=r.edges;s.adaptive_probes+=r.probes;s.zero_edge_requests+=Number(r.edges===0);s.routes[r.strategy]++;
 if(i===2){const serialized=mem.dump();const restored=new Memory(JSON.parse(serialized));assert(restored.dump()===serialized,"snapshot");mem=restored;rehydrate++;}
 s.max_snapshot_bytes=Math.max(s.max_snapshot_bytes,mem.dump().length);
 }
 evictions+=mem.evictions;
 const fresh=new Memory();fresh.register("active",m);const before=fresh.dump();const b=solve(fresh,"active",m,[base],0);assert(b.status==="BUDGET"&&fresh.dump()===before,"budget");budgetPass++;
 const other=model(seed+1000);mem.register("other",other);solve(mem,"other",other,[0]);const otherBefore=mem.get("other",0,0);assert(otherBefore!==undefined,"other");
 const changed=model(seed,2);assert(solve(mem,"active",changed,[base]).status==="UNREGISTERED","unregistered");invalid++;
 mem.register("active",changed);assert(mem.get("active",0,base)===undefined,"stale");const rr=solve(mem,"active",changed,[base]);assert(rr.values[0]===dense(changed,[base]).values[0],"changed");exact++;
 // Retention may be evicted by capacity, so check independence immediately at explicit revoke.
 const savedOther=solve(mem,"other",other,[0]).values[0];assert(savedOther===dense(other,[0]).values[0],"other exact");
 const priorOther=mem.get("other",0,0);mem.revoke("active");assert(mem.get("active",0,base)===undefined&&solve(mem,"active",changed,[base]).status==="UNREGISTERED","revoke");revoked++;assert(mem.get("other",0,0)===priorOther&&priorOther!==undefined,"independent");unaffected++;
 }stats[kind]=s;}
 return {workloads:stats,exact_value_comparisons:exact,forecast_matches:forecast,budget_refusals_atomic:budgetPass,unregistered_model_rejections:invalid,explicit_revocations:revoked,unrelated_cache_preserved:unaffected,serialization_roundtrips:rehydrate,evictions_after_restore:evictions,scope:{seeds:[301,324],models:"deterministic finite-horizon synthetic",memory:"bounded FIFO, serialized in-memory roundtrip; not disk durability or authenticity",budget:"transition evaluations only; planning/cache probes, hashing/serialization and memory cost not covered",prediction:"exact reachable dependency traversal, not learned AURA predictor",pruning:"reuse of exact memoized subproblems; no branch-and-bound approximation",snap:"HOLD",autodidact:"NOT_RUN",wall_cpu_rss:"NOT_MEASURED",physical:"HOLD"}};
}
console.log(JSON.stringify(run(), null, 2));
