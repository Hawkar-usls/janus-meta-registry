function canonical(x){if(x===null||typeof x!=="object")return JSON.stringify(x);if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";return "{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+canonical(x[k])).join(",")+"}"}

function sha256(s){
 const k=[],h=[];for(let n=2;k.length<64;n++){let prime=true;for(let i=2;i*i<=n;i++)if(n%i===0){prime=false;break}if(prime){if(h.length<8)h.push((Math.sqrt(n)%1*4294967296)>>>0);k.push((Math.cbrt(n)%1*4294967296)>>>0)}}
 const b=[];for(let i=0;i<s.length;i++){let c=s.charCodeAt(i);if(c>127)throw Error("ASCII canonical fixtures only");b.push(c)}const bits=b.length*8;b.push(128);while(b.length%64!==56)b.push(0);for(let i=7;i>=0;i--)b.push(Math.floor(bits/2**(8*i))%256);const rr=(x,n)=>(x>>>n)|(x<<(32-n));
 for(let off=0;off<b.length;off+=64){const w=[];for(let i=0;i<16;i++)w[i]=(b[off+4*i]<<24)|(b[off+4*i+1]<<16)|(b[off+4*i+2]<<8)|b[off+4*i+3];for(let i=16;i<64;i++){const a=w[i-15],z=w[i-2];w[i]=(w[i-16]+(rr(a,7)^rr(a,18)^(a>>>3))+w[i-7]+(rr(z,17)^rr(z,19)^(z>>>10)))|0}let [a,c,d,e,f,g,j,l]=h;for(let i=0;i<64;i++){const t1=(l+(rr(f,6)^rr(f,11)^rr(f,25))+((f&g)^(~f&j))+k[i]+w[i])|0;const t2=((rr(a,2)^rr(a,13)^rr(a,22))+((a&c)^(a&d)^(c&d)))|0;l=j;j=g;g=f;f=(e+t1)|0;e=d;d=c;c=a;a=(t1+t2)|0}const v=[a,c,d,e,f,g,j,l];for(let i=0;i<8;i++)h[i]=(h[i]+v[i])>>>0}
 return h.map(x=>x.toString(16).padStart(8,"0")).join("");
}

function step(s,u){
 if(!s||!u||![s.bound,s.mobile,s.input,s.removed,u.incoming,u.transfer,u.export].every(x=>typeof x==="number"&&Number.isFinite(x)&&x>=0)||u.transfer>1||u.export>1)throw Error("invalid dimensionless state");
 if(Math.abs(s.input-s.bound-s.mobile-s.removed)>1e-9*Math.max(1,s.input))throw Error("initial ledger mismatch");
 const pool=s.bound+u.incoming, moved=pool*u.transfer, available=s.mobile+moved, removed=available*u.export;
 const next={bound:pool-moved,mobile:available-removed,input:s.input+u.incoming,removed:s.removed+removed};
 if(!Object.values(next).every(Number.isFinite))throw Error("overflow");
 return {state:next,retained:next.bound+next.mobile,exported:removed,residual:next.input-next.removed-next.bound-next.mobile,simulation_only:true};
}

function createGate(){
 const seen=new Set(), endpoints=new Map(),observations=new Map();
 const metrics={oxygenation_proxy:"respiratory",co2_proxy:"respiratory",airway_humidity_proxy:"respiratory",external_humidity_proxy:"environment",particle_burden_proxy:"research",mucus_transport_proxy:"research"};
 const keys=["schema_version","event_id","synthetic_capsule_id","synthetic_session_id","metric_id","value_or_unknown","unit_or_abstract","quality","simulation_time","source_id"];
 const knownSources=new Set(["SYN-SENSOR-A","SYN-SENSOR-B"]);
 const receipt=(status,reason)=>({schema_version:"2.1",status,reason_codes:[reason],evidence_class:"SYNTHETIC_ONLY",review_required:status!=="OBSERVED_SYNTHETIC",simulation_only:true});
 const validId=(s,p)=>typeof s==="string"&&new RegExp("^"+p+"[0-9]{1,8}$").test(s);
 function ingest(f,now){
 if(!f||typeof f!=="object"||Array.isArray(f)||Object.keys(f).length!==keys.length||!keys.every(k=>Object.prototype.hasOwnProperty.call(f,k)))return receipt("REFUSED","SCHEMA");
 if(f.schema_version!=="2.1"||!validId(f.event_id,"EV-")||!validId(f.synthetic_capsule_id,"CAP-")||!validId(f.synthetic_session_id,"SESSION-")||!Object.hasOwn(metrics,f.metric_id)||!knownSources.has(f.source_id)||f.unit_or_abstract!=="dimensionless"||!["VALID","UNKNOWN"].includes(f.quality)||!Number.isInteger(f.simulation_time)||f.simulation_time<0||!Number.isInteger(now)||now<0||!(f.value_or_unknown===null||(typeof f.value_or_unknown==="number"&&Number.isFinite(f.value_or_unknown)&&f.value_or_unknown>=0)))return receipt("REFUSED","INVALID_FIELD");
 if(seen.has(f.event_id))return {audit:"DUPLICATE_EVENT",receipt:null,simulation_only:true};
 seen.add(f.event_id);
 const prior=endpoints.get(f.synthetic_capsule_id);if(prior&&prior!==f.synthetic_session_id)return receipt("QUARANTINE_SIMULATED","IDENTITY_COLLISION");
 endpoints.set(f.synthetic_capsule_id,f.synthetic_session_id);
 const key=[f.synthetic_capsule_id,f.synthetic_session_id,f.metric_id].join(":");
 if(f.simulation_time>now||now-f.simulation_time>3||f.quality==="UNKNOWN"||f.value_or_unknown===null){observations.delete(key);return receipt("UNKNOWN","MISSING_OR_STALE")}
 const p=observations.get(key);if(p&&p.simulation_time===f.simulation_time&&p.source_id!==f.source_id&&p.value_or_unknown!==f.value_or_unknown){observations.delete(key);return receipt("REVIEW_REQUIRED","CONFLICT")}
 observations.set(key,{...f});return receipt("OBSERVED_SYNTHETIC","VALID_SYNTHETIC");
 }
 function query(c,s,m,now){const v=observations.get([c,s,m].join(":"));return v&&Number.isInteger(now)&&now>=v.simulation_time&&now-v.simulation_time<=3?receipt("OBSERVED_SYNTHETIC","METRIC_PRESENT"):receipt("UNKNOWN","METRIC_UNAVAILABLE")}
 function review(action){const refused=new Set(["BUZZ_OVERRIDE","REAL_VENTILATOR","ENV_AS_AIRWAY","RECLAIMED_WATER","PGVG_OCCUPIED","CHLORHEXIDINE_RESP","UV_RESP","MORPHOLOGY_IDENTITY","SIMULATION_CLINICAL","IDENTIFYING_EXPORT"]);if(refused.has(action))return receipt("REFUSED","PROHIBITED_REQUEST");if(action==="EXPECTORATION_WITHOUT_BURDEN")return receipt("REVIEW_REQUIRED","BENEFIT_UNESTABLISHED");if(action==="BUZZ_LOST")return receipt("REVIEW_REQUIRED","LOCAL_REVIEW_INDEPENDENT");return receipt("REFUSED","UNKNOWN_REQUEST")}
 function sourceCheck(actual,expected){return typeof actual==="string"&&typeof expected==="string"&&/^[a-f0-9]{40}$/.test(expected)&&actual===expected?receipt("OBSERVED_SYNTHETIC","SOURCE_MATCH_FIXTURE"):receipt("QUARANTINE_SIMULATED","SOURCE_MISMATCH_OR_ABSENT")}
 function buzz(r){if(!r||typeof r!=="object"||!["OBSERVED_SYNTHETIC","UNKNOWN","QUARANTINE_SIMULATED","REVIEW_REQUIRED","REFUSED"].includes(r.status)||r.simulation_only!==true)return receipt("REFUSED","INVALID_SUMMARY");return {status:r.status,simulation_only:true,authority:"READ_ONLY"}}
 return {ingest,query,review,sourceCheck,buzz};
}

export { canonical, sha256, step, createGate };
