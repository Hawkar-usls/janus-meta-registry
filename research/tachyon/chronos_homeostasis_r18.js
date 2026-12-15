function run(){
 const N=64,CAP=16,T=320,W=32;
 const kinds=["sequential","alternating","random","shift","sticky","stride7","bursty","wake","switchback","jitter"];
 const cost=k=>96+((k*17)%97);
 function rng(s){let x=s>>>0;return()=>{x^=x<<13;x^=x>>>17;x^=x<<5;return x>>>0;};}
 function stream(seed,kind){const r=rng(seed+1),g=rng(seed+99999);let x=seed%N;const req=[],idle=[];for(let i=0;i<T;i++){let z=r();if(kind==="sequential")x=(x+1)%N;else if(kind==="alternating")x=i%2?seed%N:(seed+31)%N;else if(kind==="random")x=z%N;else if(kind==="shift")x=i<160?(x+1)%N:z%N;else if(kind==="sticky")x=z%10<8?x:(x+1)%N;else if(kind==="stride7")x=(x+7)%N;else if(kind==="bursty")x=(x+(i%40<25?1:z%N))%N;else if(kind==="wake")x=i<160?z%N:(x+3)%N;else if(kind==="switchback")x=(x+(i%80<40?1:7))%N;else x=(x+(z%10===0?z%N:1))%N;req.push(x);idle.push([0,32,96,192,256][g()%5]);}return {req,idle};}
 function work(k,start,end,v){for(let i=start;i<end;i++)v=(Math.imul(v^i,1664525)+1013904223)>>>0;return v;}
 const ref=Array.from({length:N},(_,k)=>work(k,0,cost(k),k+1));
 const fields=["exact","foreground","control","foregroundControl","spec","waste","useful","idleOffered","idleUsed","hits","jobs","partialHits","forecasts","correctForecast","brier","sleepSteps","awakeSteps","wakeups","sleeps","zeroIdle"];
 function sim(req,idle,mode,wake=4,record=false){
 const cache=new Map(),delta=new Map(),queue=[],counts=Array.from({length:N},()=>new Map());let prev=null,job=null,last=null,candidate=-1,streak=0,awake=false;const s=Object.fromEntries(fields.map(f=>[f,0])),trace=[];
 function put(k,v){if(cache.has(k))cache.delete(k);if(cache.size>=CAP)cache.delete(cache.keys().next().value);cache.set(k,v);}
 for(let i=0;i<req.length;i++){
 const x=req[i];if(last){const ok=+(last.k===x);s.forecasts++;s.correctForecast+=ok;s.brier+=(last.p-ok)**2;}
 let v;if(cache.has(x)){v=cache.get(x);s.hits++;if(job)s.waste+=job.done;}else if(job&&job.k===x){s.useful+=job.done;s.partialHits+=+(job.done<cost(x));s.foreground+=cost(x)-job.done;v=work(x,job.done,cost(x),job.v);}else{if(job)s.waste+=job.done;s.foreground+=cost(x);v=work(x,0,cost(x),x+1);}
 job=null;if(v!==ref[x])throw Error("value");put(x,v);s.exact++;
 let overhead=0,k=-1,p=0,eligible=false;
 if(mode==="homeo"){
 // Charge one modeled primitive for each explicitly listed monitor stage: delta, compare/update, state decision; candidate issue separate.
 if(prev!==null){overhead+=3;const d=(x-prev+N)%N;if(d===candidate)streak++;else{if(awake)s.sleeps++;awake=false;candidate=d;streak=1;}if(!awake&&streak>=wake){awake=true;s.wakeups++;}}
 if(awake){s.awakeSteps++;overhead++;k=(x+candidate)%N;p=(streak+1)/(streak+2);eligible=true;}else s.sleepSteps++;
 }else if(mode!=="demand"){
 let entropy=0,support=0;if(prev!==null){overhead++;const d=(x-prev+N)%N;if(mode==="r17"){queue.push(d);delta.set(d,(delta.get(d)||0)+1);if(queue.length>W){const old=queue.shift();const n=delta.get(old)-1;if(n)delta.set(old,n);else delta.delete(old);}}else{const m=counts[prev];m.set(x,(m.get(x)||0)+1);}}
 const m=mode==="r17"?delta:counts[x];let best=0,key=-1;for(const [j,n] of m){overhead++;support+=n;if(n>best||(n===best&&j<key)){best=n;key=j;}}
 if(support){for(const n of m.values()){overhead++;const f=n/support;entropy-=f*Math.log2(f);}k=mode==="r17"?(x+key)%N:key;p=mode==="r17"?(best+1)/(support+2):best/support;}
 overhead++;eligible=mode==="r17"?support>=3&&p>=.6&&entropy<=.8:p>=.95;
 }
 last=k>=0?{k,p}:null;prev=x;s.control+=overhead;const grant=idle[i];s.idleOffered+=grant;s.foregroundControl+=Math.max(0,overhead-grant);const remaining=Math.max(0,grant-overhead);s.idleUsed+=Math.min(grant,overhead);if(!remaining)s.zeroIdle++;
 let done=0;if(eligible&&k>=0&&!cache.has(k)&&remaining){done=Math.min(cost(k),remaining);job={k,done,v:work(k,0,done,k+1)};s.spec+=done;s.idleUsed+=done;s.jobs++;}
 if(record)trace.push([x,k,p,done,s.foreground,s.spec,s.control,s.waste,s.useful,awake,streak]);
 }
 if(job)s.waste+=job.done;if(s.spec!==s.waste+s.useful||s.idleUsed>s.idleOffered||s.sleepSteps+s.awakeSteps!==(mode==="homeo"?req.length:0))throw Error("account");
 return {s,trace};
 }
 const candidates=[];for(const wake of [2,3,4,6,8,12]){let score=0;for(let seed=1;seed<=8;seed++)for(const k of kinds.slice(0,5)){const x=stream(seed,k),r=sim(x.req,x.idle,"homeo",wake).s;score+=r.foreground+.35*r.spec+r.control;}candidates.push({wake,score});}candidates.sort((a,b)=>a.score-b.score);const frozen=candidates[0],results={};let prefix=0;
 for(const kind of kinds){results[kind]={};for(const mode of ["demand","static","r17","homeo"]){const a=Object.fromEntries(fields.map(f=>[f,0]));for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,mode,frozen.wake);for(const f of fields)a[f]+=r.s[f];}results[kind][mode]={...a,totalWork:a.foreground+a.spec+a.control,weightedCost:a.foreground+.35*a.spec+a.control,foregroundWithControl:a.foreground+a.foregroundControl,brierMean:a.forecasts?a.brier/a.forecasts:null};}
 for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,"homeo",frozen.wake,true),y=x.req.map((v,i)=>i<160?v:(v+19)%N),z=x.idle.map((v,i)=>i<160?v:256-v),q=sim(y,z,"homeo",frozen.wake,true);if(JSON.stringify(r.trace.slice(0,160))!==JSON.stringify(q.trace.slice(0,160)))throw Error("leak");prefix++;}
 }
 const totals={};for(const subset of ["original7","all10"]){totals[subset]={};for(const mode of ["demand","static","r17","homeo"]){const a={};for(const f of [...fields,"totalWork","weightedCost","foregroundWithControl"])a[f]=(subset==="original7"?kinds.slice(0,7):kinds).reduce((sum,k)=>sum+results[k][mode][f],0);totals[subset][mode]=a;}}
 // Direct state-machine wake test: fixed random-prefix then deterministic delta; all changes occur before the next prediction.
 let wakeTests=0;for(let seed=101;seed<=124;seed++){const x=stream(seed,"wake"),r=sim(x.req,x.idle,"homeo",frozen.wake,true).trace;if(!r[160+frozen.wake][9])throw Error("wake");wakeTests++;}
 return {frozen,candidates,results,totals,prefix,wakeTests,scope:{developmentSeeds:[1,8],examSeeds:[101,124],developmentFamilies:kinds.slice(0,5),heldFamilyNames:kinds.slice(5),previousSevenReplayed:true,independent:false,units:"synthetic kernel iterations plus explicitly selected abstract control primitives; not actual wall/CPU/energy; cache and JS overhead excluded",homeo:"O(1) run-length monitor for repeated modular deltas; immediate sleep on change; wake after frozen streak threshold; not general entropy estimator",idle:"current known grant, one speculative slot, partial work credited only for immediate next request; all unused work charged; foregroundWithControl adds control overflow beyond idle grant, no real scheduler",comparison:"static and r17 reuse R1.7 algorithm and streams, same workload/cache/grants; no physical observations",weighted:"foreground + .35*spec + control, assumed cost not measured; tuning on first 5 families",confidence:"streak-derived heuristic, not calibrated probability; Brier not directly comparable across selective coverage",wakeTests:"wake by index 160+threshold on 24 synthetic random-to-stride sequences, not independent"}};
}
console.log(JSON.stringify(run(),null,2));
