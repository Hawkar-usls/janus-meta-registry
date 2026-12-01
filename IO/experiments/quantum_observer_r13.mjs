function examR13(){
 const eps=1e-12,counts={},failures=[],stats={};
 const check=(g,ok,l)=>{counts[g]??={n:0,pass:0};counts[g].n++;if(ok)counts[g].pass++;else failures.push(g+":"+l);};
 const primary=["source-A","source-B","clock-primary","calibration-primary"];
 const valid=c=>c.available&&c.provenance==="PINNED_FIXTURE"&&c.lineageComplete&&c.calibration==="VALID_FIXTURE"&&c.domains.length>0&&!c.domains.some(d=>primary.includes(d))&&Number.isFinite(c.cost)&&c.cost>0&&c.p0.length===2&&c.p1.length===2&&[...c.p0,...c.p1].every(x=>Number.isFinite(x)&&x>=0&&x<=1)&&c.p0[0]<=c.p0[1]&&c.p1[0]<=c.p1[1];
 const distance=c=>Math.max(0,c.p1[0]-c.p0[1],c.p0[0]-c.p1[1]);
 function choose(cs,budget){
  return cs.filter(c=>valid(c)&&c.cost<=budget&&distance(c)>0).sort((a,b)=>distance(b)/b.cost-distance(a)/a.cost||a.cost-b.cost||a.id.localeCompare(b.id))[0]??null;
 }
 function decide(c,y){
  if(!c||!valid(c)||![0,1].includes(y))return "HOLD";
  const a=y===1?c.p0:[1-c.p0[1],1-c.p0[0]],b=y===1?c.p1:[1-c.p1[1],1-c.p1[0]];
  const low=b[0]/(b[0]+a[1]),high=b[1]/(b[1]+a[0]);
  return low>=.95?1:high<=.05?0:"HOLD";
 }
 const anchor=(id,cost=2,extra={})=>({id,cost,available:true,provenance:"PINNED_FIXTURE",lineageComplete:true,calibration:"VALID_FIXTURE",domains:["independent-device","independent-clock","independent-calibration"],p0:[.01,.02],p1:[.98,.99],...extra});
 const cheap=anchor("repeat",.1,{domains:["source-A"]}),shared=anchor("shared-clock",.2,{domains:["clock-primary"]}),unknown=anchor("unknown",.3,{lineageComplete:false}),bad=anchor("bad-cal",.4,{calibration:"INVALID"}),weak=anchor("ambiguous",.5,{p0:[.3,.7],p1:[.4,.6]}),good=anchor("independent",2),expensive=anchor("expensive",5);
 function record(group,decision,truth,cost){
  const s=stats[group]??={n:0,correct:0,wrong:0,hold:0,cost:0};s.n++;s.cost+=cost;if(decision==="HOLD")s.hold++;else if(decision===truth)s.correct++;else s.wrong++;
 }
 for(let truth=0;truth<=1;truth++)for(let n=1;n<=64;n++){
  // Replays R1.2's exact trust failure condition (not entire historical runner).
  const p=.99,log=(1-2*truth)*2*Math.log(p/(1-p)),old=1/(1+Math.exp(-log))>.5?1:0;
  check("R12_FAILURE_REPLAY",old===1-truth,n);
  const candidates=[cheap,shared,unknown,bad,weak,expensive,good];
  const selected=choose(candidates,3);
  check("ACTIVE_OBSERVER",selected?.id==="independent"&&selected.cost===2,n);
  check("COUNTERFACTUAL_REALITY",Math.abs(distance(good)-.96)<eps&&distance(weak)===0,n);
  check("FALSE_CONSENSUS",choose([cheap,shared,unknown,bad,weak],3)===null,n);
  check("ANCHOR_QUALIFICATION",!valid(cheap)&&!valid(shared)&&!valid(unknown)&&!valid(bad),n);
  for(const [group,cs,budget,outcome,expected] of [
   ["clean",[good],3,truth,truth],
   ["false_consensus",candidates,3,truth,truth],
   ["known_common_domain",[cheap,shared],3,truth,"HOLD"],
   ["unknown_lineage",[unknown],3,truth,"HOLD"],
   ["known_bad_calibration",[bad],3,truth,"HOLD"],
   ["no_anchor",[anchor("offline",2,{available:false})],3,truth,"HOLD"],
   ["insufficient_budget",[good],1,truth,"HOLD"],
   ["nonidentifiable",[weak],3,truth,"HOLD"],
   ["hidden_anchor_fault",[good],3,1-truth,1-truth],
   ["weak_diagnostic",[anchor("weak",2,{p0:[.2,.3],p1:[.7,.8]})],3,truth,"HOLD"]
  ]){
   const c=choose(cs,budget),d=decide(c,outcome);
   record(group,d,truth,c?.cost??0);
   check(group==="hidden_anchor_fault"?"RETAINED_LIMIT":"DECISION_CONTRACT",d===expected,group+":"+truth+":"+n);
  }
  check("EPISTEMIC_HUMILITY",decide(null,truth)==="HOLD"&&decide(good,null)==="HOLD",n);
 }
 // Deterministic stratified ordinary noise: 2 errors per 100 per bit, distinct from adversarial faults.
 for(let truth=0;truth<=1;truth++)for(let i=0;i<100;i++){const c=choose([good],3),d=decide(c,i<2?1-truth:truth);record("calibrated_noise",d,truth,c.cost);}
 check("NOISE_METROLOGY",stats.calibrated_noise.wrong===4&&stats.calibrated_noise.correct===196,"2% fixture error");
 const total=Object.values(counts).reduce((s,x)=>s+x.n,0);
 return {scope:"SAME_AUTHOR_SYNTHETIC_ONLY",checks:total,passed:total-failures.length,counts,failures,stats,native:"NOT_RUN",physical:"NOT_RUN",external:"NOT_RUN"};
}
const result=examR13();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
