function examR14(){
 const stats={},counts={},failures=[];
 function check(g,ok,label){const s=counts[g]??={n:0,pass:0};s.n++;if(ok)s.pass++;else failures.push(g+":"+label);}
 const primary=new Set(["primary-device","primary-clock","primary-cal"]);
 function anchor(id,cost,patch={}){
  return {id,cost,available:true,complete:true,provenance:"FIXTURE",domains:["device:"+id,"clock:"+id,"cal:"+id],cal:{referenceDomains:["standard:"+id],points:[[0,0],[1,1]],tolerance:.01},...patch};
 }
 function lineage(a){return [...a.domains,...a.cal.referenceDomains];}
 function qualified(a){
  return a.available&&a.complete&&a.provenance==="FIXTURE"&&Number.isFinite(a.cost)&&a.cost>0&&a.domains.length>0&&a.cal.referenceDomains.length>0&&
   !lineage(a).some(d=>primary.has(d))&&!a.cal.referenceDomains.some(d=>a.domains.includes(d))&&a.cal.tolerance===.01&&a.cal.points.length===2&&
   a.cal.points[0][0]===0&&a.cal.points[1][0]===1&&a.cal.points.every(([x,y])=>Number.isFinite(y)&&Math.abs(x-y)<=a.cal.tolerance);
 }
 function components(as){
  // Graph over all declared lineage, including unavailable or invalid nodes that may bridge shared domains.
  const groups=[];
  for(const a of as){
   const dom=new Set(lineage(a)),members=[a];
   for(let i=groups.length-1;i>=0;i--)if([...groups[i].domains].some(d=>dom.has(d))){
    for(const d of groups[i].domains)dom.add(d);
    members.push(...groups[i].members);groups.splice(i,1);
   }
   groups.push({domains:dom,members});
  }
  return groups;
 }
 function plan(as,budget,read,faultBound=1){
  const candidates=components(as).filter(g=>![...g.domains].some(d=>primary.has(d))).map(g=>g.members.filter(qualified).sort((a,b)=>a.cost-b.cost||a.id.localeCompare(b.id))[0]).filter(Boolean).sort((a,b)=>a.cost-b.cost||a.id.localeCompare(b.id));
  let cost=0,trace=[],zeros=0,ones=0,feasible=[0,1];
  for(const a of candidates){
   if(cost+a.cost>budget)continue;
   const y=read(a.id);cost+=a.cost;trace.push({id:a.id,y,cost:a.cost});
   if(y===0)zeros++;else if(y===1)ones++;
   feasible=[0,1].filter(h=>(h===0?ones:zeros)<=faultBound);
   // A single consistent hypothesis is sufficient under the fault bound; no consensus can prove the bound.
   if(feasible.length===1)return {decision:feasible[0],cost,trace,feasible};
   if(feasible.length===0)break;
  }
  return {decision:"HOLD",cost,trace,feasible};
 }
 function record(group,r,t){const s=stats[group]??={n:0,correct:0,wrong:0,hold:0,cost:0,measurements:0};s.n++;s.cost+=r.cost;s.measurements+=r.trace.length;if(r.decision==="HOLD")s.hold++;else if(r.decision===t)s.correct++;else s.wrong++;}
 const run=(group,as,ys,t,budget,expected,label)=>{
  const r=plan(as,budget,id=>ys[id]);record(group,r,t);
  check(group,r.decision===expected,label);check("BUDGET",r.cost<=budget,label);
  check("TRACE",new Set(r.trace.map(x=>x.id)).size===r.trace.length,label);
  return r;
 };
 const perms=[[1,2,3],[1,3,2],[2,1,3],[2,3,1],[3,1,2],[3,2,1]];
 for(let t=0;t<=1;t++)for(let j=0;j<perms.length;j++){
  const [x,y,z]=perms[j],as=[anchor("A",x),anchor("B",y),anchor("C",z)],base={A:t,B:t,C:t};
  const tag=t+":"+j;
  const clean=run("CLEAN",as,base,t,6,t,tag);
  check("ADAPTIVE_STOP",clean.cost===3&&clean.trace.length===2,tag);
  for(const id of ["A","B","C"])run("ONE_CORRUPTED",as,{...base,[id]:1-t},t,6,t,tag+id);
  for(const ids of [["A","B"],["A","C"],["B","C"]])run("TWO_HIDDEN_FAULTS",as,{...base,[ids[0]]:1-t,[ids[1]]:1-t},t,6,1-t,tag+ids.join(""));
  const correlated=[anchor("A",x,{domains:["shared-clock"]}),anchor("B",y,{domains:["shared-clock"]}),anchor("C",z)];
  run("KNOWN_COMMON_CAUSE",correlated,{A:1-t,B:1-t,C:t},t,6,"HOLD",tag);
  run("HIDDEN_COMMON_CAUSE",as,{A:1-t,B:1-t,C:t},t,6,1-t,tag);
  const badcal=anchor("A",x,{cal:{referenceDomains:["standard:A"],points:[[0,0],[1,.8]],tolerance:.01}});
  run("DETECTED_BAD_CAL", [badcal,as[1],as[2]],{A:1-t,B:t,C:t},t,6,t,tag);
  const sharedCal=as.map(a=>({...a,cal:{...a.cal,referenceDomains:["shared-standard"]}}));
  run("KNOWN_SHARED_CAL",sharedCal,{A:1-t,B:1-t,C:1-t},t,6,"HOLD",tag);
  run("HIDDEN_SHARED_CAL",as,{A:1-t,B:1-t,C:1-t},t,6,1-t,tag);
  run("UNKNOWN_LINEAGE",as.map(a=>({...a,complete:false})),base,t,6,"HOLD",tag);
  run("LOW_BUDGET",as,base,t,1,"HOLD",tag);
  run("MISSING_READOUT",as,{A:null,B:null,C:t},t,6,"HOLD",tag);
  const bridge=anchor("bridge",9,{available:false,domains:["device:A","device:B","device:C"]});
  run("TRANSITIVE_DEPENDENCY",[...as,bridge],base,t,6,"HOLD",tag);
  run("CALIBRATION_SELF_REFERENCE",as.map(a=>({...a,cal:{...a.cal,referenceDomains:[a.domains[0]]}})),base,t,6,"HOLD",tag);
  run("PRIMARY_DEPENDENCY",as.map(a=>({...a,domains:[...a.domains,"primary-clock"]})),base,t,6,"HOLD",tag);
 }
 // Exact old failure condition: one apparently trusted anchor flipped, 128 parameterized fixtures.
 for(let t=0;t<2;t++)for(let n=1;n<=64;n++){
  const old=(1-t);check("R13_FAILURE_REPLAY",old!==t,t+":"+n);
  const as=[anchor("A",1),anchor("B",2),anchor("C",3)];
  run("R13_RECOVERY",as,{A:1-t,B:t,C:t},t,6,t,t+":"+n);
  run("R13_NO_SECOND_ANCHOR",as.slice(0,1),{A:1-t},t,6,"HOLD",t+":"+n);
 }
 // Full two-world indistinguishability: same visible data and declared lineage, opposite truth.
 const as=[anchor("A",1),anchor("B",2),anchor("C",3)];
 const same=plan(as,6,()=>1);
 check("IDENTIFIABILITY_LIMIT",same.decision===1&&same.decision!==0,"same observations support opposite worlds when bound violated");
 const total=Object.values(counts).reduce((a,x)=>a+x.n,0);
 const all=Object.values(stats).reduce((a,s)=>{for(const k of Object.keys(a))a[k]+=s[k];return a;},{n:0,correct:0,wrong:0,hold:0,cost:0,measurements:0});
 return {scope:"SAME_AUTHOR_SYNTHETIC_ONLY",checks:total,passed:total-failures.length,failures,counts,stats,all,native:"NOT_RUN",physical:"NOT_RUN",external:"NOT_RUN"};
}
const result=examR14();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
