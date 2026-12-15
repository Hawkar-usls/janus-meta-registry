function run(){
 const N=64,CAP=16,T=320,W=32;
 const kinds=["sequential","alternating","random","shift","sticky","stride7","bursty"];
 const cost=k=>96+((k*17)%97);
 function rng(s){let x=s>>>0;return()=>{x^=x<<13;x^=x>>>17;x^=x<<5;return x>>>0;};}
 function stream(seed,kind){const r=rng(seed+1),g=rng(seed+99999);let x=seed%N;const req=[],idle=[];for(let i=0;i<T;i++){let z=r();if(kind==="sequential")x=(x+1)%N;else if(kind==="alternating")x=i%2?seed%N:(seed+31)%N;else if(kind==="random")x=z%N;else if(kind==="shift")x=i<160?(x+1)%N:z%N;else if(kind==="sticky")x=z%10<8?x:(x+1)%N;else if(kind==="stride7")x=(x+7)%N;else x=(x+(i%40<25?1:z%N))%N;req.push(x);idle.push([0,32,96,192,256][g()%5]);}return {req,idle};}
 function work(k,start,end,v){for(let i=start;i<end;i++)v=(Math.imul(v^i,1664525)+1013904223)>>>0;return v;}
 const ref=Array.from({length:N},(_,k)=>work(k,0,cost(k),k+1));
 const fields=["exact","foreground","control","spec","waste","useful","idleOffered","idleUsed","hits","jobs","partialHits","correctForecast","forecasts","brier","gateReject","entropyReject","cacheReject","noIdle"];
 function sim(req,idle,mode,config,record=false){
  const cache=new Map(),delta=new Map(),queue=[],counts=Array.from({length:N},()=>new Map());let prev=null,job=null,last=null;const s=Object.fromEntries(fields.map(f=>[f,0])),trace=[],bins=Array.from({length:5},()=>({n:0,sumP:0,hits:0}));let calN=0,calHits=0;
  function put(k,v){if(cache.has(k))cache.delete(k);if(cache.size>=CAP)cache.delete(cache.keys().next().value);cache.set(k,v);}
  for(let i=0;i<req.length;i++){
   const x=req[i];if(last){const ok=+(last.k===x);s.forecasts++;s.correctForecast+=ok;s.brier+=(last.p-ok)**2;let b=bins[Math.min(4,Math.floor(last.p*5))];b.n++;b.sumP+=last.p;b.hits+=ok;calN++;calHits+=ok;}
   let v;if(cache.has(x)){v=cache.get(x);s.hits++;if(job)s.waste+=job.done;}else if(job&&job.k===x){s.useful+=job.done;s.partialHits+=+(job.done<cost(x));s.foreground+=cost(x)-job.done;v=work(x,job.done,cost(x),job.v);}else{if(job)s.waste+=job.done;s.foreground+=cost(x);v=work(x,0,cost(x),x+1);}
   job=null;if(v!==ref[x])throw Error("value");put(x,v);s.exact++;
   let overhead=0,k=-1,p=0,entropy=0,support=0;
   if(mode!=="demand"){
    if(prev!==null){overhead++;const d=(x-prev+N)%N;if(mode==="adaptive"){queue.push(d);delta.set(d,(delta.get(d)||0)+1);if(queue.length>W){const old=queue.shift();const n=delta.get(old)-1;if(n)delta.set(old,n);else delta.delete(old);}}else{const m=counts[prev];m.set(x,(m.get(x)||0)+1);}}
    const m=mode==="adaptive"?delta:counts[x];let best=0,key=-1;for(const [j,n] of m){overhead++;support+=n;if(n>best||(n===best&&j<key)){best=n;key=j;}}
    if(support){for(const n of m.values()){overhead++;const f=n/support;entropy-=f*Math.log2(f);}k=mode==="adaptive"?(x+key)%N:key;p=mode==="adaptive"?(best+1)/(support+2):best/support;}
    overhead++;last=k>=0?{k,p}:null;
   }
   prev=x;s.control+=overhead;const grant=idle[i];s.idleOffered+=grant;const remaining=Math.max(0,grant-overhead);s.idleUsed+=Math.min(grant,overhead);
   let done=0;if(mode!=="demand"&&k>=0){
    if(cache.has(k))s.cacheReject++;else if(!remaining)s.noIdle++;else if(mode==="adaptive"&&entropy>config.entropy)s.entropyReject++;
    else if(mode==="adaptive"&&(support<config.min||p<config.threshold||p* Math.min(cost(k),remaining)<=config.lambda*Math.min(cost(k),remaining)))s.gateReject++;
    else if(mode==="static"&&p<.95)s.gateReject++;
    else{done=Math.min(cost(k),remaining);job={k,done,v:work(k,0,done,k+1)};s.spec+=done;s.idleUsed+=done;s.jobs++;}
   }
   if(record)trace.push([x,k,p,done,s.foreground,s.spec,s.control,s.waste,s.useful]);
  }
  if(job)s.waste+=job.done;
  if(s.spec!==s.waste+s.useful||s.idleUsed>s.idleOffered)throw Error("account");
  return {s,bins,trace};
 }
 const dev=kinds.slice(0,5),held=kinds.slice(5),candidates=[];
 for(const threshold of [.6,.75,.9])for(const min of [3,6,12])for(const entropy of [.8,1.5,2.5]){
 const c={threshold,min,entropy,lambda:.35};let score=0;for(let seed=1;seed<=8;seed++)for(const k of dev){const x=stream(seed,k),r=sim(x.req,x.idle,"adaptive",c).s;score+=r.foreground+.35*r.spec+r.control;}c.score=score;candidates.push(c);}
 candidates.sort((a,b)=>a.score-b.score);const frozen=candidates[0],results={};let prefix=0;
 for(const kind of kinds){results[kind]={};for(const mode of ["demand","static","adaptive"]){const a=Object.fromEntries(fields.map(f=>[f,0])),bins=Array.from({length:5},()=>({n:0,sumP:0,hits:0}));for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,mode,frozen);for(const f of fields)a[f]+=r.s[f];for(let i=0;i<5;i++)for(const f of ["n","sumP","hits"])bins[i][f]+=r.bins[i][f];}results[kind][mode]={...a,totalWork:a.foreground+a.spec+a.control,weightedCost:a.foreground+.35*a.spec+a.control,brierMean:a.forecasts?a.brier/a.forecasts:null,bins};}
 for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,"adaptive",frozen,true),y=x.req.map((v,i)=>i<160?v:(v+19)%N),z=x.idle.map((v,i)=>i<160?v:256-v),q=sim(y,z,"adaptive",frozen,true);if(JSON.stringify(r.trace.slice(0,160))!==JSON.stringify(q.trace.slice(0,160)))throw Error("leak");prefix++;}
 }
 return {frozen,candidates,results,prefix,scope:{devSeeds:[1,8],evalSeeds:[101,124],developmentFamilies:dev,notUsedInTuningFamilies:held,synthetic:true,independent:false,units:"modeled work units; each kernel iteration 1, each selected predictor primitive 1; excludes actual JS overhead/cache operations; not measured seconds, CPU or energy",idle:"known exogenous current gap grant; predictor consumes gap first, excess control counted in total/weighted cost; foreground metric excludes control, no actual concurrent scheduler; no future request exposed; partial work reusable only on immediately next request, otherwise discarded; final job charged as waste",cache:"same LRU16 plus one temporary speculative slot for both prefetch strategies; no speculative cache pollution",static:"R1.6-like first-order empirical threshold .95, adapted to same one-slot idle budget; not exact R1.6 implementation",weighted:"foreground + 0.35*speculative + control; assumed value of idle work, not physical energy",confidence:"Laplace-smoothed frequency of rolling global delta, not calibrated guarantee; Brier computed on all forecasts with observed successor, including rejected jobs",training:"grid selection on dev sequences, no native weights"}};
}
console.log(JSON.stringify(run(),null,2));
