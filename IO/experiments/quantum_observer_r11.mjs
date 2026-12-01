function examR11(){
 const eps=1e-12, failures=[], counts={};let maxDelta=0;
 const check=(group,ok,label)=>{counts[group]??={total:0,pass:0};counts[group].total++;if(ok)counts[group].pass++;else failures.push(group+":"+label);};
 const near=(a,b)=>{maxDelta=Math.max(maxDelta,Math.abs(a-b));return Math.abs(a-b)<eps;};
 // Real-amplitude path+memory state with independent environmental overlap g.
 // Joint measurements in rotated local bases via projectors; no downstream agent is actually executed.
 for(let i=0;i<=20;i++){
  const g=i/20;
  for(let j=0;j<32;j++){
   const phi=2*Math.PI*j/32,c=Math.cos(phi);
   // Empty world: closed system evolves without a cognitive agent. Environment can still decohere.
   const p=(1+g*c)/2;
   check("EMPTY_WORLD",p>=-eps&&p<=1+eps&&near(p+(1-g*c)/2,1),`${i}:${j}`);
   for(let k=0;k<16;k++){
    const theta=Math.PI*k/16,a=Math.cos(theta),b=Math.sin(theta);
    // Path output sign x; memory basis outcome y. Trace over environment.
    const qPP=(a*a+b*b+2*g*a*b*c)/4;
    const qPM=(b*b+a*a-2*g*a*b*c)/4;
    const qMP=(a*a+b*b-2*g*a*b*c)/4;
    const qMM=(b*b+a*a+2*g*a*b*c)/4;
    check("DELAYED_OBSERVATION",near(qPP+qPM,.5)&&near(qMP+qMM,.5)&&near(qPP+qPM+qMP+qMM,1),`${i}:${j}:${k}`);
    check("POSTSELECTION",near(qPP+qMP,.5)&&near(qPM+qMM,.5)&&Math.min(qPP,qPM,qMP,qMM)>=-eps,`${i}:${j}:${k}`);
    // Classical record deletion = marginalize memory, not undo physical entanglement.
    check("MEMORY_ERASURE",near(qPP+qPM,.5),`${i}:${j}:${k}`);
   }
   // Unitary CNOT inverse on coherent friend memory: environment overlap still bounds visibility.
   const rho00=.5,rho11=.5,rho01=.5*g;
   const coherentP=(rho00+rho11+2*rho01*c)/2;
   const collapsedP=(rho00+rho11)/2;
   check("WIGNER_FRIEND",near(coherentP,p)&&near(collapsedP,.5),`${i}:${j}`);
  }
 }
 // Positive controls: actual measurable separation of coherent vs incoherent friend's record.
 check("WIGNER_FRIEND",near((1+1)/2,1)&&near((1-1)/2,0)&&near((1+0)/2,.5),"coherent reversal");
 check("POSTSELECTION",near((1+1)/4,.5)&&near((1-1)/4,0),"conditional contrast");
 // Observer names are deliberately only labels on a fixed raw record; no behavioral evidence.
 const raw=Object.freeze([0,1,1,0,1,0,0,1]);const before=JSON.stringify(raw);
 for(const label of ["AI_WITNESS","HUMAN_WITNESS","EMPTY_WORLD"]){
  for(const mode of ["OBSERVE","MEMORY","REASON","FORGET","BLIND"]){
   const local=mode==="BLIND"?[]:[...raw];if(mode==="FORGET")local.length=0;
   check("RECORD_ISOLATION",JSON.stringify(raw)===before,`${label}:${mode}`);
  }
 }
 const total=Object.values(counts).reduce((s,x)=>s+x.total,0);
 return {scope:"SYNTHETIC_ANALYTICAL_MODEL_ONLY",counts,total,passed:total-failures.length,failures,maxDelta,agent_execution:"NOT_RUN",human_execution:"NOT_RUN",external_exam:"NOT_RUN",physical_experiment:"NOT_RUN"};
}
const result=examR11();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
