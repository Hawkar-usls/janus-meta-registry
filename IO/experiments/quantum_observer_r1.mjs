function exam(){
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
 const mul=(k,a)=>[k[0][0]*a[0]+k[0][1]*a[1],k[1][0]*a[0]+k[1][1]*a[1]];
 const I=[[1,0],[0,1]], P0=[[1,0],[0,0]],P1=[[0,0],[0,1]],X=[[0,1],[1,0]];
 const channels={identity:[I],dephase:[P0,P1],flip:[X],reset:[P0,[[0,1],[0,0]]],damping:[[[1,0],[0,Math.sqrt(.7)]],[[0,Math.sqrt(.3)],[0,0]]]};
 const eps=1e-12;let checks=0;const failures=[];
 function check(ok,label){checks++;if(!ok)failures.push(label);}
 for(let i=0;i<=20;i++){
  const v=i/20,a=[1,0],b=[v,Math.sqrt(1-v*v)],d=Math.sqrt(1-v*v);
  check(Math.abs(d*d+v*v-1)<eps,`duality ${i}`);
  for(const [name,ks] of Object.entries(channels)){
   const traceA=ks.reduce((s,k)=>s+dot(mul(k,a),mul(k,a)),0);
   const traceB=ks.reduce((s,k)=>s+dot(mul(k,b),mul(k,b)),0);
   const cross=ks.reduce((s,k)=>s+dot(mul(k,a),mul(k,b)),0);
   check(Math.abs(traceA-1)<eps&&Math.abs(traceB-1)<eps&&Math.abs(cross-v)<eps,`reduced path ${i} ${name}`);
   for(let j=0;j<32;j++){
    const c=Math.cos(2*Math.PI*j/32);
    const actual=(traceA+traceB+2*c*cross)/4;
    check(Math.abs(actual-(1+v*c)/2)<eps,`phase ${i} ${name} ${j}`);
   }
  }
 }
 // Orthogonal markers, eraser projection: conditional fringes opposite, unconditioned flat.
 for(let j=0;j<32;j++){
  const c=Math.cos(2*Math.PI*j/32),plus=(1+c)/2,minus=(1-c)/2;
  check(Math.abs((plus+minus)/2-.5)<eps,`eraser ${j}`);
 }
 // A non-trace-preserving selection must not be accepted as a local unconditional channel.
 const plusK=[[.5,.5],[.5,.5]],a=[1,0],b=[0,1];
 check(Math.abs(dot(mul(plusK,a),mul(plusK,a))-1)>eps&&Math.abs(dot(mul(plusK,a),mul(plusK,b)))>eps,"postselection negative control");
 return {scope:"SYNTHETIC_ANALYTICAL_MODEL_ONLY",checks,passed:checks-failures.length,failures,physical_experiment:"NOT_RUN",native_janus:"NOT_RUN",external_exam:"NOT_RUN"};
}
const result=exam();
console.log(JSON.stringify(result,null,2));
if(result.failures.length) process.exitCode=1;
