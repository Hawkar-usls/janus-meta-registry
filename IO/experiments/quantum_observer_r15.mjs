function examR15(){
 const worlds=Array.from({length:32},(_,i)=>({id:i,x:i&1,b:(i>>1)&1,c:(i>>2)&1,d:(i>>3)&1,e:(i>>4)&1}));
 // x: classical committed event; b: primary bias; c: challenge reference bias;
 // d: alternative detector bias; e: failure to set intervention target to zero.
 const definitions=[
  {id:"repeat",cost:1,fn:w=>w.x^w.b},
  {id:"challenge",cost:2,fn:w=>w.b^w.c},
  {id:"reference_check",cost:3,fn:w=>w.c},
  {id:"alternate",cost:2,fn:w=>w.x^w.d},
  {id:"alternate_check",cost:3,fn:w=>w.d},
  {id:"intervention",cost:2,fn:w=>w.b^w.e},
  {id:"intervention_control",cost:3,fn:w=>w.e}
 ];
 const catalog=definitions.map(({id,cost})=>({id,cost,qualified:true}));
 const table=new Map(definitions.map(m=>[m.id,worlds.map(m.fn)]));
 const predict=(m,w)=>table.get(m.id)[w.id];
 const ambiguity=ws=>ws.filter(w=>w.x===0).length*ws.filter(w=>w.x===1).length;
 const score=(ws,m)=> (ambiguity(ws)-Math.max(...[0,1].map(v=>ambiguity(ws.filter(w=>predict(m,w)===v)))))/m.cost;
 const eligible=(m,remaining)=>m.qualified===true&&m.cost<=remaining&&Number.isFinite(m.cost)&&m.cost>0&&table.has(m.id);
 function choose(ws,cs,budget){
  return cs.filter(m=>eligible(m,budget)&&score(ws,m)>0).sort((a,b)=>score(ws,b)-score(ws,a)||a.cost-b.cost||a.id.localeCompare(b.id))[0]??null;
 }
 // Recalculate worst-case cross-label pair survival by explicit enumeration.
 function audit(ws,cs,budget,m){
  const pairs=[];for(const a of ws)for(const b of ws)if(a.x===0&&b.x===1)pairs.push([a,b]);
  const options=cs.filter(q=>eligible(q,budget)).map(q=>{
   const survives=[0,1].map(v=>pairs.filter(([a,b])=>predict(q,a)===v&&predict(q,b)===v).length);
   return {q,s:(pairs.length-Math.max(...survives))/q.cost};
  }).filter(o=>o.s>0).sort((a,b)=>b.s-a.s||a.q.cost-b.q.cost||a.q.id.localeCompare(b.q.id));
  return (m?.id??null)===(options[0]?.q.id??null);
 }
 function run(y,cs,budget,read,selector=choose){
  let ws=worlds.filter(w=>(w.x^w.b)===y),left=[...cs],cost=0,trace=[],auditPass=true;
  while(new Set(ws.map(w=>w.x)).size>1){
   const m=selector(ws,left,budget-cost);
   if(!audit(ws,left,budget-cost,m)){auditPass=false;break;}
   if(!m)break;
   const v=read(m.id);cost+=m.cost;
   const old=ws.length;
   if(v===0||v===1)ws=ws.filter(w=>predict(m,w)===v);
   left=left.filter(q=>q.id!==m.id);
   trace.push({id:m.id,v:v??null,old,remaining:ws.length});
  }
  const xs=[...new Set(ws.map(w=>w.x))];
  return {decision:auditPass&&xs.length===1?xs[0]:"HOLD",cost,trace,auditPass,worlds:ws.map(w=>w.id)};
 }
 const checks={},stats={},failures=[];
 const check=(g,ok,l)=>{const z=checks[g]??={n:0,pass:0};z.n++;if(ok)z.pass++;else failures.push(g+":"+l);};
 const subset=(...ids)=>catalog.filter(m=>ids.includes(m.id));
 function measure(g,w,cs,budget,override={},expected=w.x,selector=choose){
  const y=w.x^w.b;
  const r=run(y,cs,budget,id=>Object.hasOwn(override,id)?override[id]:table.get(id)[w.id],selector);
  const z=stats[g]??={n:0,correct:0,wrong:0,hold:0,cost:0,queries:0};z.n++;z.cost+=r.cost;z.queries+=r.trace.length;
  if(r.decision==="HOLD")z.hold++;else if(r.decision===w.x)z.correct++;else z.wrong++;
  check(g,r.decision===expected,w.id);check("BUDGET",r.cost<=budget,w.id);
  check("MONOTONIC",r.trace.every(t=>t.remaining<=t.old),w.id);
  check("NO_REPEAT",new Set(r.trace.map(t=>t.id)).size===r.trace.length,w.id);
  return r;
 }
 for(const w of worlds){
  measure("CALIBRATION_ROUTE",w,subset("challenge","reference_check","repeat"),5);
  measure("ALTERNATE_ROUTE",w,subset("alternate","alternate_check"),5);
  measure("INTERVENTION_ROUTE",w,subset("intervention","intervention_control"),5);
  measure("FULL_CATALOG",w,catalog,15);
  measure("EQUIVALENT_WORLDS",w,subset("repeat"),9,{},"HOLD");
  measure("UNKNOWN_REFERENCE",w,subset("challenge"),9,{},"HOLD");
  measure("UNVERIFIED_INTERVENTION",w,subset("intervention"),9,{},"HOLD");
  measure("LOW_BUDGET",w,subset("challenge","reference_check"),2,{},"HOLD");
  measure("MISSING_REFERENCE",w,subset("challenge","reference_check"),5,{reference_check:null},"HOLD");
  measure("DECLARED_DEPENDENCY",w,subset("challenge","reference_check").map(m=>m.id==="reference_check"?{...m,qualified:false}:m),5,{},"HOLD");
  // Outside modeled world: an unmodeled corruption of the purported reference output.
  measure("FORGED_REFERENCE",w,subset("challenge","reference_check"),5,{reference_check:1-w.c},1-w.x);
  measure("FORGED_INTERVENTION_CONTROL",w,subset("intervention","intervention_control"),5,{intervention_control:1-w.e},1-w.x);
  const corrupt=measure("RECURSIVE_SELECTOR",w,catalog,15,{},"HOLD",()=>catalog[0]);
  check("RECURSIVE_AUDIT",!corrupt.auditPass,w.id);
  const equivalent=worlds.find(v=>v.x!==w.x&&(v.x^v.b)===(w.x^w.b)&&(v.b^v.c)===(w.b^w.c)&&(v.x^v.d)===(w.x^w.d)&&(v.b^v.e)===(w.b^w.e));
  check("EXPLICIT_EQUIVALENCE",Boolean(equivalent),w.id);
 }
 // Replay historical failure *conditions*: R1.4 two hidden faults 36, hidden common cause 12, hidden shared calibration 12.
 for(const [kind,n] of [["two_hidden_faults",36],["hidden_common_cause",12],["hidden_shared_calibration",12]]){
  for(let i=0;i<n;i++){
   const x=i%2,w=worlds.find(w=>w.x===x&&w.b===1&&w.c===((i>>1)&1)&&w.d===((i>>2)&1)&&w.e===0);
   // The original wrong consensus is y=1-x; not assumed as truth.
   check("R14_NEGATIVE_REPLAY",(w.x^w.b)===1-x,kind+i);
   measure("R14_RECOVERY_QUALIFIED",w,subset("challenge","reference_check"),5);
   measure("R14_NO_SYMMETRY_BREAK",w,subset("challenge"),5,{},"HOLD");
  }
 }
 const total=Object.values(checks).reduce((a,s)=>a+s.n,0);
 const all=Object.values(stats).reduce((a,s)=>{for(const k of Object.keys(a))a[k]+=s[k];return a;},{n:0,correct:0,wrong:0,hold:0,cost:0,queries:0});
 return {scope:"SAME_AUTHOR_SYNTHETIC_ONLY",worlds:worlds.length,checks:total,passed:total-failures.length,failures,groups:checks,stats,all,native:"NOT_RUN",physical:"NOT_RUN",external:"NOT_RUN"};
}
const result=examR15();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
