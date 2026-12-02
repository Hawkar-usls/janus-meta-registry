function run(){
 const check=(cond,msg)=>{if(!cond)throw Error(msg)};
 const q=[];
 for(const n of [4,8,12,16]){
  let dp=new Map([["0,0",1]]),edges=0;
  const add=(m,k,a)=>m.set(k,(m.get(k)||0)+a);
  for(let t=0;t<n;t++){const next=new Map();for(const [k,a] of dp){const [x,c]=k.split(",").map(Number);for(let d=0;d<2;d++){edges++;add(next,`${x+2*d-1},${d}`,a*(c&&d?-1:1)/Math.sqrt(2));}}dp=next;}
  const ref=new Map();let fullEdges=0;
  function walk(t,x,c,a){if(t===n){add(ref,`${x},${c}`,a);return;}for(let d=0;d<2;d++){fullEdges++;walk(t+1,x+2*d-1,d,a*(c&&d?-1:1)/Math.sqrt(2));}}
  walk(0,0,0,1);
  const error=Math.max(...[...dp].map(([k,a])=>Math.abs(a-ref.get(k))));
  const norm=[...dp.values()].reduce((s,a)=>s+a*a,0);
  check(error<1e-12&&Math.abs(norm-1)<1e-12,"quantum");
  q.push({steps:n,histories:2**n,terminal_states:dp.size,enumeration_edges:fullEdges,compressed_edges:edges,edge_ratio:fullEdges/edges,max_amplitude_error:error,norm});
 }
 const H=9,W=7,A=3;
 const next=(x,a)=>Math.max(0,Math.min(W-1,x+a-1));
 const cost=(seed,t,x,a)=>{let z=Math.imul(seed+1,0x9e3779b1)^Math.imul(t+11,0x85ebca6b)^Math.imul(x+3,0xc2b2ae35)^Math.imul(a+5,0x27d4eb2d);z=Math.imul(z^(z>>>16),0x7feb352d);return (z>>>0)%23;};
 let planning=0,reverse=0,bruteEdges=0,dpEdges=0,revEdges=0,causal=0,rejected=0,clean=0,loopCycles=0,nonunique=0,unique=0,none=0;
 const examples=[];
 for(let seed=101;seed<125;seed++){
  const goal=seed%W;
  let val=Array.from({length:W},(_,x)=>Math.abs(x-goal)*17);
  let counts=Array.from({length:W},(_,x)=>x===goal?1:0);
  const policy=[];
  for(let t=H-1;t>=0;t--){
   const layer=[],nv=[],nc=[];
   for(let x=0;x<W;x++){let best=Infinity,ba=0,cnt=0;for(let a=0;a<A;a++){const y=next(x,a),v=cost(seed,t,x,a)+val[y];dpEdges++;if(v<best){best=v;ba=a;}cnt+=counts[y];revEdges++;}nv.push(best);nc.push(cnt);layer.push(ba);}
   val=nv;counts=nc;policy[t]=layer;
  }
  for(let x=0;x<W;x++){
   let best=Infinity,found=0;
   function full(t,y,c){if(t===H){best=Math.min(best,c+Math.abs(y-goal)*17);if(y===goal)found++;return;}for(let a=0;a<A;a++){bruteEdges++;full(t+1,next(y,a),c+cost(seed,t,y,a));}}
   full(0,x,0);
   let y=x,pc=0;for(let t=0;t<H;t++){const a=policy[t][y];pc+=cost(seed,t,y,a);y=next(y,a);}pc+=Math.abs(y-goal)*17;
   check(val[x]===best&&pc===best,"planning");planning++;
   check(counts[x]===found,"reverse");reverse++;
   if(seed===101&&x===0)examples.push({seed,start:x,goal,optimal_cost:best,compatible_histories:found});
  }
  // Prospective input contract: observation must exist and be available by cutoff.
  function predict(records,cutoff){let used=[],blocked=[];for(const r of records){if(!Number.isInteger(r.event)||!Number.isInteger(r.available)||r.available<r.event||r.event>cutoff||r.available>cutoff)blocked.push(r.id);else used.push(r.value);}return {prediction:used.reduce((a,b)=>a+b,0)%2,blocked};}
  const past=[{id:"p",event:1,available:2,value:seed%2}];
  const p=predict(past,3);check(p.blocked.length===0,"clean");clean++;
  for(const rec of [{id:"future",event:4,available:4,value:1},{id:"late",event:2,available:4,value:1},{id:"invalid",event:4,available:2,value:1},{id:"missing",event:2,value:1}]){
    const r=predict([...past,rec],3);check(r.prediction===p.prediction&&r.blocked[0]===rec.id,"causal");causal++;rejected++;
  }
 }
 // Exhaustively classify deterministic maps of a 3-state toy loop.
 for(let code=0;code<27;code++){
  const f=[code%3,Math.floor(code/3)%3,Math.floor(code/9)%3];
  const fixed=[0,1,2].filter(x=>f[x]===x);
  if(fixed.length===0)none++;else if(fixed.length===1)unique++;else nonunique++;
  for(let start=0;start<3;start++){let x=start,seen=new Set();while(!seen.has(x)&&f[x]!==x){seen.add(x);x=f[x];}if(f[x]!==x)loopCycles++;}
 }
 return {quantum:q,planning:{seeds:[101,124],horizon:H,states:W,actions:A,queries:planning,optimal_matches:planning,enumeration_edges:bruteEdges,dp_edges:dpEdges,query_amortized_edge_ratio:bruteEdges/dpEdges,policy_rollout_edges:planning*H,ratio_including_rollout:bruteEdges/(dpEdges+planning*H)},reverse:{exact_count_matches:reverse,dp_edges:revEdges,scope:"known terminal observation; retrospective only"},groundhog_fixed_point:{maps:27,zero_fixed_points:none,unique_fixed_point:unique,multiple_fixed_points:nonunique,nonconverging_start_map_pairs:loopCycles,total_start_map_pairs:81},causal_guard:{clean_preserved:clean,forbidden_cases:causal,rejected,scope:"metadata contract only; forged timestamps and hidden derived leakage not tested"},example:examples[0],limitations:["Deterministic toy models, not real observations","Seeds chosen in this run; not independently held out","Operation counts only; no measured CPU/wall time or peak memory","Quantum walk is forward time only","Classical cost model is known at planning time; no future measurements used","Fixed-point search is a mathematical toy, not a physical CTC","Native training and external entropy not tested"]};
}
console.log(JSON.stringify(run(), null, 2));
