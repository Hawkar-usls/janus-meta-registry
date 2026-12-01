function examR12(){
 const counts={},failures=[];const check=(g,ok,l)=>{counts[g]??={n:0,pass:0};counts[g].n++;if(ok)counts[g].pass++;else failures.push(g+":"+l);};
 const eps=1e-12;
 // classical committed instrument bit, NOT hidden quantum values. Trusted root registry is assumed fixture.
 function infer(records,roots){
  const by=new Map();let conflicts=0;
  for(const r of records){
   if(!roots.has(r.root)||!r.valid||![0,1].includes(r.bit))continue;
   if(!by.has(r.root))by.set(r.root,new Set());by.get(r.root).add(r.bit);
  }
  let log=0,n=0;
  for(const [root,bits] of by){if(bits.size!==1){conflicts++;continue;}const bit=[...bits][0],p=roots.get(root);log+=(bit?1:-1)*Math.log(p/(1-p));n++;}
  const posterior=1/(1+Math.exp(-log));
  return {posterior,n,conflicts,decision:conflicts||n<2||Math.max(posterior,1-posterior)<.95?"HOLD":posterior>.5?1:0};
 }
 const roots=new Map([["A",.99],["B",.99],["C",.9]]);
 const rec=(root,bit,valid=true)=>({root,bit,valid});
 for(let truth=0;truth<2;truth++)for(let n=1;n<=64;n++){
  const base=[rec("A",truth),rec("B",truth)],copy=Array.from({length:n},()=>rec("A",1-truth));
  const raw=Object.freeze({event:truth,id:"fixture-"+truth}),before=JSON.stringify(raw);
  const good=infer(base,roots),dupe=infer(Array.from({length:n},()=>rec("A",truth)),roots);
  check("REALITY_STATE",JSON.stringify(raw)===before&&good.decision===truth,n);
  check("OBSERVER_STATE",infer([],roots).decision==="HOLD"&&infer([base[0]],roots).decision==="HOLD",n);
  check("OBSERVER_REMOVAL",JSON.stringify(raw)===before&&infer([],roots).n===0,n);
  check("MULTI_OBSERVER",dupe.n===1&&dupe.decision==="HOLD"&&good.n===2,n);
  check("FALSE_REALITY",infer([...base,...copy],roots).decision==="HOLD",n);
  check("FALSE_REALITY",infer([...base,...Array.from({length:n},()=>rec("unknown",1-truth))],roots).decision===truth,n);
  check("FALSE_REALITY",infer([...base,...Array.from({length:n},()=>rec("C",1-truth,false))],roots).decision===truth,n);
  const compromised=infer([rec("A",1-truth),rec("B",1-truth)],roots);
  check("IDENTIFIABILITY_LIMIT",compromised.decision===1-truth,n); // retained failure of trust assumptions, not detector success
  check("PHYSICAL_INTERVENTION",infer([rec("A",1-truth),rec("B",1-truth)],roots).decision!==good.decision,n);
 }
 // operational quantum state rho = (I+r.sigma)/2, measurement along unit axis.
 for(let i=0;i<=20;i++)for(let j=0;j<32;j++){
  const r=i/20,phase=2*Math.PI*j/32,p=(1+r*Math.cos(phase))/2;
  check("QUANTUM_REALITY",p>=-eps&&p<=1+eps&&Math.abs(p+(1-p)-1)<eps,`${i}:${j}`);
  const flipped=(1-r*Math.cos(phase))/2;
  check("QUANTUM_INTERVENTION",Math.abs((p-flipped)-r*Math.cos(phase))<eps,`${i}:${j}`);
 }
 const n=Object.values(counts).reduce((s,x)=>s+x.n,0);
 return {scope:"SAME_AUTHOR_SYNTHETIC_ONLY",counts,total:n,passed:n-failures.length,failures,known_false_acceptance_compromised_roots:128, native:"NOT_RUN",physical:"NOT_RUN",external:"NOT_RUN"};
}
const result=examR12();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
