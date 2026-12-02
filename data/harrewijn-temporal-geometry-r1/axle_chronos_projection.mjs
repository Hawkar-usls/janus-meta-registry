// AXLE CHRONOS R2: offline read-only projection of supplied evidence snapshots.
// Inputs must come from an independently authenticated GitHub read path.
// No network, no state writes, no execution/dispatch authority; not an attestation verifier.
export function projectChronos(rows){
 const allowed={A:"Hawkar-usls/Janus",B:"Hawkar-usls/janus-meta-registry"},wakePaths={A:["essence-readonly-heartbeat.yml","rowan-autonomous-readonly.yml","rowan-lapis-fundamentum-autonomous-consumer.yml"],B:["janus-sentinel-mesh.yml","janus-autonomy-bounded-wake-guardian.yml","janus-rowan-ecosystem-sync-witness.yml"]};
 const check=(ok,reason)=>{if(!ok)throw Error(reason)};
 const stamp=x=>{check(typeof x==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(x)&&Number.isFinite(Date.parse(x)),"TIMESTAMP");return Date.parse(x)};
 const hash=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
 const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
 const unique=new Map(),runids=new Set(),wakeids=new Set();
 for(const row of rows){
  const v=row.record?.delta?.version;check(Number.isInteger(v)&&v>=13&&v<=16,"CAP");
  if(unique.has(v)){check(canonical(unique.get(v))===canonical(row),"CONFLICT");continue}
  unique.set(v,row);
 }
 const points=[];let graph="67f4eb6e4225febc4da2ab29efdc8db25561a5830b587bd3f4175830b24d9be2",priorTime=-Infinity;
 for(const [v,row] of [...unique.entries()].sort((a,b)=>a[0]-b[0])){
  const {record:r,run:a,wake:w,node,repository}=row,d=r.delta,owner=v%2?"A":"B";
  check(v===13+points.length,"GAP");check(node===owner&&d.writer===owner&&repository===allowed[owner],"WRITER");
  check(d.cap==="chrono.r9c.heartbeat.fixture.v1"&&d.before===graph&&hash(d.after)&&d.after!==d.before&&hash(d.parent)&&hash(d.ack_previous_record),"GRAPH_LINK");
  if(v===13)check(d.parent==="ebfc3f97d03621c83d9a4d407264033fdf25c9a3f42499e5d71432c3374f66c3","ANCHOR");
  check(canonical(d.ops)===canonical([["add",v-1,v+7],["del",v-1,v]]),"OPS");
  check(a.repository===repository&&a.head_repository===repository&&a.id===r.run_id&&a.attempt===r.run_attempt&&a.head_sha===r.source_sha&&a.head_branch==="main"&&a.path===".github/workflows/chrono-dna-r9c-heartbeat.yml"&&a.event===r.event&&["schedule","workflow_run"].includes(a.event)&&a.status==="completed"&&a.conclusion==="success","RUN_BINDING");
  check(!runids.has(repository+":"+a.id),"RUN_REUSED");runids.add(repository+":"+a.id);
  const start=stamp(a.created_at),end=stamp(a.updated_at);check(start<=end&&start>=priorTime&&end<Date.parse("2026-11-29T00:00:00Z"),"TIME_ORDER");
  let wakeLag=null;
  if(a.event==="workflow_run"){
   check(w&&w.id===r.wake_run_id&&w.repository===repository&&w.head_repository===repository&&w.event==="schedule"&&w.status==="completed"&&w.conclusion==="success"&&w.head_branch==="main"&&wakePaths[owner].some(p=>w.path===".github/workflows/"+p),"WAKE_BINDING");
   const ws=stamp(w.created_at),we=stamp(w.updated_at);check(ws<=we&&we<=start&&start-ws<=86400000,"WAKE_ORDER");
   const k=repository+":"+w.id;check(!wakeids.has(k),"WAKE_REUSED");wakeids.add(k);wakeLag=(start-we)/1000;
  }else check(w===null&&r.wake_run_id===null,"WAKE_UNEXPECTED");
  const dt=new Date(end),y=dt.getUTCFullYear(),m=dt.getUTCMonth(),day=Date.UTC(y,m,dt.getUTCDate()),dayMs=86400000,n=(day-Date.UTC(2026,0,1))/dayMs;
  const annual=(day-Date.UTC(y,0,1))/(Date.UTC(y+1,0,1)-Date.UTC(y,0,1)),monthly=(dt.getUTCDate()-1)/new Date(Date.UTC(y,m+1,0)).getUTCDate(),weekly=((dt.getUTCDay()+6)%7)/7;
  points.push({generation:v,node,source:r.event,run_id:r.run_id,wake_id:r.wake_run_id,wake_lag_seconds:wakeLag,run_updated_at:a.updated_at,utc_day_index:n,phases_degrees:[annual,monthly,weekly].map(p=>360*p),helix:[Math.cos(2*Math.PI*annual),Math.sin(2*Math.PI*annual),n],graph_before:d.before,graph_after:d.after,semantic_status:"RECORD_AND_RUN_METADATA_MATCH__ATTESTATION_NOT_REVERIFIED"});
  graph=d.after;priorTime=end;
 }
 return {points,latest_observed_generation:points.at(-1)?.generation??null,graph_head:points.length?graph:null,policy:"READ_ONLY_NO_AUTHORITY",attestation_reverified:false};
}
