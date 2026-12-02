function run(){
 const N=64,CAP=16,T=320;
 const old=["sequential","alternating","random","shift","sticky","stride7","bursty","wake","switchback","jitter"], kinds=[...old,"motif","context","motifShift","noisyMotif","longMotif"];
 const cost=k=>96+((k*17)%97);
 function rng(s){let x=s>>>0;return()=>{x^=x<<13;x^=x>>>17;x^=x<<5;return x>>>0;};}
 function stream(seed,kind){const r=rng(seed+1),g=rng(seed+99999);let x=seed%N;const req=[],idle=[];for(let i=0;i<T;i++){let z=r();if(kind==="sequential")x=(x+1)%N;else if(kind==="alternating")x=i%2?seed%N:(seed+31)%N;else if(kind==="random")x=z%N;else if(kind==="shift")x=i<160?(x+1)%N:z%N;else if(kind==="sticky")x=z%10<8?x:(x+1)%N;else if(kind==="stride7")x=(x+7)%N;else if(kind==="bursty")x=(x+(i%40<25?1:z%N))%N;else if(kind==="wake")x=i<160?z%N:(x+3)%N;else if(kind==="switchback")x=(x+(i%80<40?1:7))%N;else if(kind==="jitter")x=(x+(z%10===0?z%N:1))%N;else if(kind==="motif")x=(x+[1,3,7][i%3])%N;else if(kind==="context")x=(x+[1,2,1,7][i%4])%N;else if(kind==="motifShift")x=(x+(i<160?[1,3,7][i%3]:[2,8,5][i%3]))%N;else if(kind==="noisyMotif")x=(x+(z%10===0?z%N:[1,3,7][i%3]))%N;else x=(x+[1,2,1,2,7,1,2,1,2,9][i%10])%N;req.push(x);idle.push([0,32,96,192,256][g()%5]);}return {req,idle};}
 function work(k,start,end,v){for(let i=start;i<end;i++)v=(Math.imul(v^i,1664525)+1013904223)>>>0;return v;}
 const ref=Array.from({length:N},(_,k)=>work(k,0,cost(k),k+1));
 const fields=["exact","foreground","control","foregroundControl","spec","waste","useful","idleOffered","idleUsed","jobs","reflexJobs","cortexJobs","cortexChecks","sleepSkips","forecasts","correctForecast","contextResets"];
 function sim(req,idle,mode,cfg,record=false){
 const cache=new Map(),ctx=new Map();let prev=null,lastDelta=-1,beforeDelta=-1,streak=0,awake=false,job=null,last=null,clock=0,backoff=0,missStreak=0;
 const s=Object.fromEntries(fields.map(f=>[f,0])),trace=[];
 function put(k,v){if(cache.has(k))cache.delete(k);if(cache.size>=CAP)cache.delete(cache.keys().next().value);cache.set(k,v);}
 for(let i=0;i<req.length;i++){
 const x=req[i];if(last){s.forecasts++;s.correctForecast+=+(last.k===x);}
 let v,hit=cache.has(x);if(hit){v=cache.get(x);if(job)s.waste+=job.done;}else if(job&&job.k===x){s.useful+=job.done;s.foreground+=cost(x)-job.done;v=work(x,job.done,cost(x),job.v);}else{if(job)s.waste+=job.done;s.foreground+=cost(x);v=work(x,0,cost(x),x+1);}
 job=null;if(v!==ref[x])throw Error("value");put(x,v);s.exact++;
 let overhead=0,k=-1,source="";
 if(mode!=="demand"){
 if(prev!==null){overhead+=3;const d=(x-prev+N)%N;if(d===lastDelta)streak++;else{awake=false;streak=1;}if(streak>=4)awake=true;
 if(mode==="symbiosis"||mode==="alwaysCortex"){
 // Constant-size last-outcome run per two-delta context. All updates use current observed transition only.
 if(beforeDelta>=0){overhead+=3;const key=beforeDelta*N+lastDelta;const e=ctx.get(key);if(e&&e.next===d){e.run++;}else{if(e)s.contextResets++;ctx.set(key,{next:d,run:1});}}
 beforeDelta=lastDelta;
 }
 lastDelta=d;
 }
 if(awake&&mode!=="alwaysCortex"){overhead++;k=(x+lastDelta)%N;source="reflex";}
 else if(mode==="symbiosis"||mode==="alwaysCortex"){
 // Skip expensive lookups on warm cache hits or zero idle grants; periodic recheck after repeated misses.
 overhead++;if(mode==="alwaysCortex"||(!hit&&idle[i]>overhead&&(clock>=backoff||mode==="alwaysCortex"))){
 overhead+=2;s.cortexChecks++;const e=beforeDelta>=0?ctx.get(beforeDelta*N+lastDelta):null;
 if(e&&e.run>=cfg.support){k=(x+e.next)%N;source="cortex";missStreak=0;backoff=clock;}
 else{missStreak++;if(mode==="symbiosis")backoff=clock+Math.min(cfg.maxBackoff,1<<Math.min(5,Math.floor(missStreak/3)));}
 }else s.sleepSkips++;
 }
 }
 last=k>=0?{k}:null;prev=x;clock++;s.control+=overhead;const grant=idle[i];s.idleOffered+=grant;s.foregroundControl+=Math.max(0,overhead-grant);const remaining=Math.max(0,grant-overhead);s.idleUsed+=Math.min(grant,overhead);
 let done=0;if(k>=0&&!cache.has(k)&&remaining){done=Math.min(cost(k),remaining);job={k,done,v:work(k,0,done,k+1)};s.spec+=done;s.idleUsed+=done;s.jobs++;if(source==="reflex")s.reflexJobs++;else s.cortexJobs++;}
 if(record)trace.push([x,k,source,done,s.foreground,s.spec,s.control,s.waste,s.useful,backoff]);
 }
 if(job)s.waste+=job.done;if(s.spec!==s.waste+s.useful||s.idleUsed>s.idleOffered)throw Error("account");
 return {s,trace};
 }
 const dev=["sequential","random","shift","sticky","motif","context"], candidates=[];
 for(const support of [2,3,4,6])for(const maxBackoff of [2,4,8,16]){const c={support,maxBackoff};let score=0;for(let seed=1;seed<=8;seed++)for(const k of dev){const x=stream(seed,k),r=sim(x.req,x.idle,"symbiosis",c).s;score+=r.foreground+.35*r.spec+r.control;}c.score=score;candidates.push(c);}
 candidates.sort((a,b)=>a.score-b.score);const frozen=candidates[0],results={};let prefix=0;
 for(const kind of kinds){results[kind]={};for(const mode of ["demand","reflex","alwaysCortex","symbiosis"]){const a=Object.fromEntries(fields.map(f=>[f,0]));for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,mode,frozen);for(const f of fields)a[f]+=r.s[f];}results[kind][mode]={...a,totalWork:a.foreground+a.spec+a.control,weightedCost:a.foreground+.35*a.spec+a.control,foregroundWithControl:a.foreground+a.foregroundControl};}
 for(let seed=101;seed<=124;seed++){const x=stream(seed,kind),r=sim(x.req,x.idle,"symbiosis",frozen,true),y=x.req.map((v,i)=>i<160?v:(v+19)%N),z=x.idle.map((v,i)=>i<160?v:256-v),q=sim(y,z,"symbiosis",frozen,true);if(JSON.stringify(r.trace.slice(0,160))!==JSON.stringify(q.trace.slice(0,160)))throw Error("leak");prefix++;}
 }
 const totals={};for(const subset of ["original10","new5","all15"]){totals[subset]={};for(const mode of ["demand","reflex","alwaysCortex","symbiosis"]){const a={};for(const f of [...fields,"totalWork","weightedCost","foregroundWithControl"])a[f]=(subset==="original10"?old:subset==="new5"?kinds.slice(10):kinds).reduce((sum,k)=>sum+results[k][mode][f],0);totals[subset][mode]=a;}}
 if(totals.original10.reflex.totalWork!==8508604||totals.original10.demand.totalWork!==8156331)throw Error("R18 regression");
 return {frozen,candidates,results,totals,prefix,scope:{developmentSeeds:[1,8],examSeeds:[101,124],developmentFamilies:dev,notTunedFamilies:kinds.filter(k=>!dev.includes(k)),independent:false,units:"modeled kernel iterations plus selected control stages; no physical time, CPU, RSS, energy or actual scheduler measurements; not exhaustive operations",context:"two previous modular deltas, consecutive same-successor observations per context; no persistent storage, bounded by 4096 contexts; backoff controls prediction lookup only, learning updates continue",baseline:"reflex reproduces R1.8 on original ten families; alwaysCortex disables reflex and backoff, not a single-factor ablation",idle:"current grant known, speculative slot independent of LRU, partial work only for immediate next request; no concurrent execution",weighted:"foreground + .35*spec + control, assumed, tuned on development set",reference:"deterministic kernel output integrity, not prediction accuracy",native:"not run",physical:"hold"}};
}
console.log(JSON.stringify(run(),null,2));
