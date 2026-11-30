function init(p=40,c=20,mp=20,mc=20,rp=30,rc=30){
 const vals=[p,c,mp,mc,rp,rc];if(!vals.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=1000000))throw Error("invalid initial inventory");
 return {p,c,mp,mc,rp,rc,particleInput:0,particleExport:0,mucinSynthesis:0,mucinExport:0,initialParticle:p+c,initialMucin:mp+mc+rp+rc};
}

function step(s,x){
 const ks=["p","c","mp","mc","rp","rc","particleInput","particleExport","mucinSynthesis","mucinExport","initialParticle","initialMucin"];
 if(!s||Object.keys(s).sort().join()!==ks.sort().join()||!Object.values(s).every(v=>Number.isSafeInteger(v)&&v>=0&&v<1e9))throw Error("invalid state");
 const fields=["ip","ic","sp","sc","releaseP","releaseC","move","out","mMove","mOut"];
 if(!x||Object.keys(x).sort().join()!==fields.sort().join()||!Object.values(x).every(v=>Number.isSafeInteger(v)&&v>=0&&v<=1000000))throw Error("invalid flux");
 if(x.releaseP>s.rp+x.sp||x.releaseC>s.rc+x.sc||x.move>s.p+x.ip||x.out>s.c+x.ic||x.mMove>s.mp+x.releaseP||x.mOut>s.mc+x.releaseC)throw Error("unavailable flux");
 const t={...s,p:s.p+x.ip-x.move,c:s.c+x.ic-x.out+x.move,mp:s.mp+x.releaseP-x.mMove,mc:s.mc+x.releaseC-x.mOut+x.mMove,rp:s.rp+x.sp-x.releaseP,rc:s.rc+x.sc-x.releaseC,particleInput:s.particleInput+x.ip+x.ic,particleExport:s.particleExport+x.out,mucinSynthesis:s.mucinSynthesis+x.sp+x.sc,mucinExport:s.mucinExport+x.mOut};
 if(t.p+t.c+t.particleExport!==t.initialParticle+t.particleInput||t.mp+t.mc+t.rp+t.rc+t.mucinExport!==t.initialMucin+t.mucinSynthesis)throw Error("ledger mismatch");
 return t;
}

function compareProfile(a,b){
 if(!a||!b||a.method!==b.method||a.matrix!==b.matrix||a.metric!==b.metric||a.unit!==b.unit||a.window!==b.window||a.region!==b.region)return "NOT_COMPARABLE";
 return "DESCRIPTIVE_MATCH_ONLY";
}

function chemical(features){
 if(!Array.isArray(features)||features.length===0)return "UNKNOWN";
 const seen=new Set();
 for(const f of features){
 if(!f||Object.keys(f).sort().join()!=="compound,matrix,method,status,unit,value"||typeof f.compound!=="string"||seen.has(f.compound)||f.matrix!=="machine_generated_smoke"||f.method!=="GCxGC_TOFMS"||f.unit!=="SNR"||!["DETECTED","ND"].includes(f.status)||!(f.status==="ND"?f.value===null:Number.isFinite(f.value)&&f.value>0))return "UNKNOWN";
 seen.add(f.compound);
 }
 return "DESCRIPTIVE_PROFILE_ONLY";
}

function temporal(a,b){
 if(compareProfile(a,b)!=="DESCRIPTIVE_MATCH_ONLY")return "DURABLE_BENEFIT_NOT_ESTABLISHED";
 return "REVIEW_REQUIRED";
}

function admission(r){return {status:r?.class==="PUBLIC_TABLE"?"REVIEW_CANDIDATE":"HOLD",learning_write:false,medical_authority:false};}

const zero=()=>({ip:0,ic:0,sp:0,sc:0,releaseP:0,releaseC:0,move:0,out:0,mMove:0,mOut:0});

function demo(){
 let a=init(),b=init();
 const arrA=[{...a}],arrB=[{...b}];
 for(let k=0;k<12;k++){
 // arbitrary illustrative integer fluxes, no timing, biomedical parameter or intervention mapping.
 for(const [idx,s,arr] of [[0,a,arrA],[1,b,arrB]]){
  const x=zero();x.move=Math.min(s.p,4);x.out=Math.min(s.c,5);x.ip=idx&&k>=3?6:0;
  x.sp=idx?0:2;x.sc=idx?0:2;
  x.releaseP=Math.min(s.rp+x.sp,2);x.releaseC=Math.min(s.rc+x.sc,2);
  x.mMove=Math.min(s.mp+x.releaseP,2);x.mOut=Math.min(s.mc+x.releaseC,3);
  const t=step(s,x);if(idx)b=t;else a=t;arr.push({...t});
 }
 }
 return {A:arrA,B:arrB};
}
export {init,step,compareProfile,chemical,temporal,admission,zero,demo};
