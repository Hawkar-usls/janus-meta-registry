function run(){
 const N=64,CAP=16,T=160,steps=128;
 function rng(seed){let x=seed>>>0;return ()=>{x=(Math.imul(x,1664525)+1013904223)>>>0;return x;};}
 function stream(seed,kind){const r=rng(seed);let x=seed%N;return Array.from({length:T},(_,i)=>{const z=r()>>>16;if(kind==="sequential")x=(x+1)%N;else if(kind==="alternating")x=(i%2?seed%N:(seed+31)%N);else if(kind==="random")x=z%N;else if(kind==="shift")x=i<80?(x+1)%N:z%N;else if(kind==="sticky")x=z%10<8?x:(x+1)%N;return x;});}
 function work(k){let x=k+1;for(let i=0;i<steps;i++)x=(Math.imul(x^i,1664525)+1013904223)>>>0;return x;}
 const ref=Array.from({length:N},(_,k)=>work(k));
 function sim(xs,mode,threshold=.75,minCount=3,record=false){
  const cache=new Map(),counts=Array.from({length:N},()=>new Uint32Array(N)),tot=new Uint32Array(N);
  let prev=null,miss=0,prefetch=0,used=0,waste=0,hit=0,skipped=0,predictChecks=0,exact=0;const trace=[];
  function put(k,v,p){if(cache.size===CAP){const key=cache.keys().next().value;if(cache.get(key).p)waste++;cache.delete(key);}cache.set(k,{v,p});}
  for(const x of xs){
   let e=cache.get(x);if(e){hit++;if(e.p)used++;cache.delete(x);cache.set(x,{v:e.v,p:false});}else{miss++;e={v:work(x),p:false};put(x,e.v,false);}
   if(e.v!==ref[x])throw Error("wrong result");exact++;
   if(prev!==null){counts[prev][x]++;tot[prev]++;}prev=x;
   let target=-1,best=0;
   if(mode!=="demand"){for(let k=0;k<N;k++){predictChecks++;if(counts[x][k]>best){best=counts[x][k];target=k;}}
    if(target>=0&&tot[x]>=minCount&&best/tot[x]>=threshold){if(!cache.has(target)){put(target,work(target),true);prefetch++;}else skipped++;}else target=-1;
   }
   if(record)trace.push({x,target,miss,prefetch,used,waste});
  }
  let pending=0;for(const e of cache.values())if(e.p)pending++;
  if(prefetch!==used+waste+pending)throw Error("accounting");
  return {exact,miss,hit,prefetch,used,waste,pending,compute:miss+prefetch,predictChecks,skipped,trace};
 }
 const kinds=["sequential","alternating","random","shift","sticky"];
 const candidates=[];for(const threshold of [.5,.7,.85,.95])for(const minCount of [1,2,3,5])candidates.push({threshold,minCount});
 const objective=r=>r.miss+.35*r.compute;
 for(const c of candidates){let score=0;for(let seed=1;seed<=16;seed++)for(const k of kinds)score+=objective(sim(stream(seed,k),"learned",c.threshold,c.minCount));c.score=score;}
 candidates.sort((a,b)=>a.score-b.score||b.minCount-a.minCount||b.threshold-a.threshold);const frozen=candidates[0];
 const fields=["exact","miss","hit","prefetch","used","waste","pending","compute","predictChecks","skipped"];
 const out={};let causal=0;
 for(const k of kinds){
  const totals={};for(const mode of ["demand","aggressive","learned"]){const agg=Object.fromEntries(fields.map(f=>[f,0]));for(let seed=101;seed<=124;seed++){const xs=stream(seed,k);const r=mode==="learned"?sim(xs,mode,frozen.threshold,frozen.minCount):sim(xs,mode,.5,1);for(const f of fields)agg[f]+=r[f];}totals[mode]=agg;}
  for(let seed=101;seed<=124;seed++){const xs=stream(seed,k),prefix=xs.slice(0,80),other=prefix.concat(xs.slice(80).map(x=>(x+17)%N));const a=sim(xs,"learned",frozen.threshold,frozen.minCount,true).trace.slice(0,80),b=sim(other,"learned",frozen.threshold,frozen.minCount,true).trace.slice(0,80);if(JSON.stringify(a)!==JSON.stringify(b))throw Error("future leak");causal++;}
  out[k]=totals;
 }
 return {frozen,candidates,workloads:out,causal_prefix_invariance:causal,scope:{train_seeds:[1,16],eval_seeds:[101,124],same_generator_families:true,independent:false,cache_capacity:CAP,keys:N,requests_per_sequence:T,iterations_per_compute:steps,objective:"foreground misses + 0.35 * all work calls; development choice, not measured time",cost:"compute calls include all prefetch including final unconsumed; prediction checks counted separately; no CPU, wall or RSS measurement",policy:"online first-order transition counts; only observed requests; maximum one speculative key per request; no future oracle; sequential simulator with no real idle-time overlap",reference:"deterministic function, cache value integrity only",limitations:"No prefetch on initially unseen transitions unless threshold met; held-out seeds not external; no dense DP comparison since independent key workload; no persistent storage or native training in this runner"}};
}
console.log(JSON.stringify(run(),null,2));
