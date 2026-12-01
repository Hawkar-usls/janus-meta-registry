function examR16(){
 const checks={},stats={},failures=[];
 const check=(g,ok,label)=>{const s=checks[g]??={n:0,pass:0};s.n++;if(ok)s.pass++;else failures.push(g+":"+label);};
 function compile(spec){
  const actions=[],nodes=new Set(["x"]),used=new Set(),domains=new Set();
  if(!Array.isArray(spec.routes)||spec.routes.length<1)throw Error("routes");
  for(const r of spec.routes){
   if(domains.has(r.domain)||r.path[0]!=="x"||r.path.at(-1)!=="zero"||new Set(r.path).size!==r.path.length)throw Error("invalid route");
   domains.add(r.domain);
   for(const v of r.path.slice(1,-1)){if(used.has(v))throw Error("shared internal node");used.add(v);nodes.add(v);}
   for(let j=0;j<r.path.length-1;j++){
    const a=r.path[j],b=r.path[j+1];
    if(r.id==="primary"&&j===0)continue;
    const cost=r.costs[j];if(!Number.isFinite(cost)||cost<=0)throw Error("cost");
    actions.push({id:r.id+":"+a+":"+b,domain:r.domain,a,b,cost,kind:b==="zero"?"reference":a==="x"?"alternative":"challenge"});
   }
  }
  return {actions,variables:[...nodes],primary:spec.routes.find(r=>r.id==="primary").path[1]};
 }
 function build(spec){
  const c=compile(spec),worlds=Array.from({length:2**c.variables.length},(_,i)=>Object.fromEntries(c.variables.map((v,j)=>[v,(i>>j)&1])));
  for(const w of worlds)w.zero=0;
  const masks=[0];
  for(const d of new Set(c.actions.map(a=>a.domain))){
   const ids=c.actions.map((a,i)=>a.domain===d?i:-1).filter(i=>i>=0);
   for(let m=1;m<2**ids.length;m++)masks.push(ids.reduce((acc,k,j)=>acc|(((m>>j)&1)<<k),0));
  }
  const variants=[];
  for(const w of worlds){
   const clean=c.actions.reduce((acc,a,i)=>acc|((w[a.a]^w[a.b])<<i),0);
   for(const mask of masks)variants.push({x:w.x,y:w.x^w[c.primary],read:clean^mask,w,mask,clean});
  }
  return {...c,worlds,variants,masks};
 }
 function planner(model,bound,allowed){
  const variants=model.variants.filter(v=>bound===1||v.mask===0);
  const actions=model.actions;
  const memo=new Map();
  function state(y,known,ones){return variants.filter(v=>v.y===y&&(v.read&known)===ones);}
  function solve(y,known,ones,available){
   const key=[y,known,ones,available].join(":");
   if(memo.has(key))return memo.get(key);
   const ws=state(y,known,ones),labels=new Set(ws.map(w=>w.x));
   if(labels.size===1)return {cost:0,id:-1,decision:[...labels][0]};
   if(!ws.length)return {cost:Infinity,id:-1,decision:"HOLD"};
   let best={cost:Infinity,id:-1,decision:"HOLD"};
   for(let i=0;i<actions.length;i++)if(available&(1<<i)){
    const bit=1<<i,branches=[0,1].filter(z=>ws.some(w=>Boolean(w.read&bit)===Boolean(z)));
    if(branches.length<2)continue;
    const v=actions[i].cost+Math.max(...branches.map(z=>solve(y,known|bit,ones|(z?bit:0),available&~bit).cost));
    if(v<best.cost)best={cost:v,id:i,decision:"HOLD"};
   }
   memo.set(key,best);return best;
  }
  function greedy(y,known,ones,available){
   const ws=state(y,known,ones),pair=ss=>ss.filter(w=>w.x===0).length*ss.filter(w=>w.x===1).length;
   if(new Set(ws.map(w=>w.x)).size===1)return -1;
   let best=0,id=-1;
   for(let i=0;i<actions.length;i++)if(available&(1<<i)){
    const bit=1<<i,score=(pair(ws)-Math.max(pair(ws.filter(w=>!(w.read&bit))),pair(ws.filter(w=>w.read&bit))))/actions[i].cost;
    if(score>best){best=score;id=i;}
   }return id;
  }
  function run(y,read,budget,mode="exact"){
   let known=0,ones=0,available=allowed,cost=0,trace=[];
   while(true){
    const ws=state(y,known,ones),labels=new Set(ws.map(w=>w.x));
    if(labels.size===1)return {decision:[...labels][0],cost,trace};
    if(!ws.length)return {decision:"HOLD",cost,trace};
    const plan=solve(y,known,ones,available);
    const i=mode==="exact"?(plan.cost<=budget-cost?plan.id:-1):greedy(y,known,ones,available);
    if(i<0||actions[i].cost>budget-cost)return {decision:"HOLD",cost,trace};
    const bit=1<<i,z=read(i);cost+=actions[i].cost;available&=~bit;trace.push(i);
    if(z===0||z===1){known|=bit;if(z)ones|=bit;}
   }
  }
  return {run,solve,memo};
 }
 const specs=[
  {id:"three_short_paths",routes:[{id:"primary",domain:"A",path:["x","b","c","zero"],costs:[0,2,3]},{id:"alternate",domain:"B",path:["x","d","zero"],costs:[2,3]},{id:"intervention",domain:"C",path:["x","e","zero"],costs:[2,3]}]},
  {id:"deep_meta_calibration",routes:[{id:"primary",domain:"A",path:["x","b","c","zero"],costs:[0,1,4]},{id:"alternate",domain:"B",path:["x","d","zero"],costs:[3,1]},{id:"intervention",domain:"C",path:["x","e","f","zero"],costs:[2,1,3]}]}
 ];
 function record(g,r,x){const s=stats[g]??={n:0,correct:0,wrong:0,hold:0,cost:0,queries:0,maxCost:0};s.n++;s.cost+=r.cost;s.queries+=r.trace.length;s.maxCost=Math.max(s.maxCost,r.cost);if(r.decision==="HOLD")s.hold++;else if(r.decision===x)s.correct++;else s.wrong++;}
 const models=[];
 for(const spec of specs){
  const m=build(spec),all=(1<<m.actions.length)-1,budget=m.actions.reduce((s,a)=>s+a.cost,0),honest=planner(m,0,all),robust=planner(m,1,all);
  const disabled=m.actions.reduce((s,a,i)=>a.domain==="C"?s:s|(1<<i),0),limited=planner(m,1,disabled);
  const historical=[];
  for(const v of m.variants.filter(v=>v.mask===0)){
   for(const route of spec.routes){
    const parity=m.actions.reduce((s,a,i)=>a.domain===route.domain?s^((v.clean>>i)&1):s,route.id==="primary"?v.y:0);
    check("GENERATED_ROUTE_PARITY",parity===v.x,spec.id+route.id);
   }
   const read=i=>(v.read>>i)&1;
   const e=honest.run(v.y,read,budget),g=honest.run(v.y,read,budget,"greedy");
   record("HONEST_EXACT",e,v.x);record("HONEST_GREEDY",g,v.x);
   check("HONEST_RESOLUTION",e.decision===v.x&&g.decision===v.x,spec.id);
   check("EXACT_COST",e.cost<=g.cost,spec.id);
   const tooLow=robust.run(v.y,read,robust.solve(v.y,0,0,all).cost-1);
   record("INSUFFICIENT_GUARANTEE_BUDGET",tooLow,v.x);
   check("BUDGET_HOLD",tooLow.decision==="HOLD",spec.id);
   const noC=limited.run(v.y,read,budget);
   record("UNQUALIFIED_ROUTE",noC,v.x);
   check("UNQUALIFIED_HOLD",noC.decision==="HOLD",spec.id);
   // Two distinct route domains corrupted: outside bound, can falsely resolve.
   const a=m.actions.findIndex(q=>q.domain==="A"),b=m.actions.findIndex(q=>q.domain==="B");
   const bad=robust.run(v.y,i=>((v.clean^((1<<a)|(1<<b)))>>i)&1,budget);
   record("TWO_HIDDEN_DOMAIN_FAULTS",bad,v.x);
   check("OUTSIDE_BOUND_LIMIT",bad.decision===1-v.x,spec.id);
   if(spec.id==="three_short_paths"){
    for(const dom of ["A","C"]){
     const i=m.actions.findIndex(q=>q.domain===dom&&q.kind==="reference");
     const forged=v.clean^(1<<i);
     const rr=robust.run(v.y,j=>(forged>>j)&1,budget);
     record("R15_FORGED_CONTROL_CONDITIONS",rr,v.x);
     check("R15_RECOVERY",rr.decision===v.x,dom);
    }
   }
  }
  for(const v of m.variants){
   const read=i=>(v.read>>i)&1,e=robust.run(v.y,read,budget),g=robust.run(v.y,read,budget,"greedy");
   record("BOUNDED_EXACT",e,v.x);record("BOUNDED_GREEDY",g,v.x);
   check("BOUNDED_RESOLUTION",e.decision===v.x&&g.decision===v.x,spec.id);
   check("BOUNDED_COST",e.cost<=budget&&g.cost<=budget&&e.trace.length===new Set(e.trace).size,spec.id);
  }
  models.push({id:spec.id,variables:m.variables.length,worlds:m.worlds.length,generated:m.actions,variants:m.variants.length,exactHonestWorst:honest.solve(0,0,0,all).cost,exactBoundedWorst:robust.solve(0,0,0,all).cost,modelMemoStates:robust.memo.size});
 }
 for(const bad of [{...specs[0],routes:specs[0].routes.map((r,i)=>i===2?{...r,domain:"A"}:r)},{...specs[0],routes:specs[0].routes.map((r,i)=>i===2?{...r,path:["x","d","zero"]}:r)}]){
  let reject=false;try{compile(bad);}catch{reject=true;}check("KNOWN_DEPENDENCY_REJECT",reject,"graph");
 }
 const total=Object.values(checks).reduce((s,v)=>s+v.n,0);
 return {scope:"SAME_AUTHOR_SYNTHETIC_ONLY",checks:total,passed:total-failures.length,failures,groups:checks,models,stats,native:"NOT_RUN",physical:"NOT_RUN",external:"NOT_RUN"};
}
const result=examR16();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
