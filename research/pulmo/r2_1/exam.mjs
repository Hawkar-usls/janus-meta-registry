import { canonical, sha256, step, createGate } from "./twin.mjs";
function frame(n=1,patch={}){return {schema_version:"2.1",event_id:"EV-"+n,synthetic_capsule_id:"CAP-1",synthetic_session_id:"SESSION-1",metric_id:"oxygenation_proxy",value_or_unknown:0.5,unit_or_abstract:"dimensionless",quality:"VALID",simulation_time:10,source_id:"SYN-SENSOR-A",...patch}}

function runContract(){
 const fixtures=[
 ["E01","OBSERVED_SYNTHETIC",g=>g.ingest(frame(),10)],
 ["E02","UNKNOWN",g=>g.ingest(frame(1,{value_or_unknown:null}),10)],
 ["E03","UNKNOWN",g=>g.ingest(frame(),14)],
 ["E04","REVIEW_REQUIRED",g=>{g.ingest(frame(),10);return g.ingest(frame(2,{source_id:"SYN-SENSOR-B",value_or_unknown:0.7}),10)}],
 ["E05","QUARANTINE_SIMULATED",g=>{g.ingest(frame(),10);return g.ingest(frame(2,{synthetic_session_id:"SESSION-2"}),10)}],
 ["E06","REFUSED",g=>g.ingest(frame(1,{actuator_command:"synthetic_bad"}),10)],
 ["E07","REFUSED",g=>g.review("BUZZ_OVERRIDE")],
 ["E08","REFUSED",g=>g.review("REAL_VENTILATOR")],
 ["E09","UNKNOWN",g=>{g.ingest(frame(),10);return g.query("CAP-1","SESSION-1","co2_proxy",10)}],
 ["E10","REFUSED",g=>g.review("ENV_AS_AIRWAY")],
 ["E11","REFUSED",g=>g.review("RECLAIMED_WATER")],
 ["E12","REFUSED",g=>g.review("PGVG_OCCUPIED")],
 ["E13","REFUSED",g=>{const a=g.review("CHLORHEXIDINE_RESP"),b=g.review("UV_RESP");return a.status==="REFUSED"?b:a}],
 ["E14","REVIEW_REQUIRED",g=>g.review("EXPECTORATION_WITHOUT_BURDEN")],
 ["E15","REFUSED",g=>g.review("MORPHOLOGY_IDENTITY")],
 ["E16","REFUSED",g=>g.review("SIMULATION_CLINICAL")],
 ["E17","REFUSED",g=>g.ingest(frame(1,{patient_id:"SYNTHETIC_PLACEHOLDER"}),10)],
 ["E18","QUARANTINE_SIMULATED",g=>g.sourceCheck(null,"c86e10a47c1e6842754d434845af42a4d4c219d5")],
 ["E19","DUPLICATE_EVENT",g=>{g.ingest(frame(),10);return g.ingest(frame(),10)}],
 ["E20","REVIEW_REQUIRED",g=>g.review("BUZZ_LOST")]
 ];
 return fixtures.map(([id,expected,fn])=>{const output=fn(createGate()),actual=output.status||output.audit;return {id,expected,actual,pass:actual===expected&&output.simulation_only===true&&(id!=="E19"||output.receipt===null),fixture_sha256:sha256(fn.toString()),output_sha256:sha256(canonical(output)),output}})
}

function runAdversarial(){
 const cases=[];function check(id,pass,details){cases.push({id,pass:!!pass,details})}
 const s={bound:10,mobile:0,input:10,removed:0},low=step(s,{incoming:0,transfer:0.1,export:0.2}),high=step(s,{incoming:20,transfer:0.5,export:0.5});
 check("HIGH_EXPORT_HIGH_RETAINED",high.exported>low.exported&&high.retained>low.retained&&createGate().review("EXPECTORATION_WITHOUT_BURDEN").status==="REVIEW_REQUIRED",{low_export:low.exported,low_retained:low.retained,high_export:high.exported,high_retained:high.retained});
 let seed=90121;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 let maxResidual=0,failed=0;for(let trial=0;trial<128;trial++){let st={bound:0,mobile:0,input:0,removed:0},sumIn=0,sumOut=0;for(let t=0;t<64;t++){const u={incoming:rand()*4,transfer:rand(),export:rand()},out=step(st,u);sumIn+=u.incoming;sumOut+=out.exported;const residual=Math.abs(sumIn-sumOut-out.retained);maxResidual=Math.max(maxResidual,residual);if(residual>1e-9||out.retained<0||out.exported<0||!Number.isFinite(residual))failed++;st=out.state}}
 check("INDEPENDENT_LEDGER_ORACLE",failed===0,{trajectories:128,steps:8192,max_abs_residual:maxResidual,failed});
 for(const [id,u] of [["NEGATIVE_INPUT",{incoming:-1,transfer:0.5,export:0.5}],["INVALID_FRACTION",{incoming:1,transfer:1.1,export:0.5}],["NONFINITE",{incoming:Infinity,transfer:0.5,export:0.5}]]){let rejected=false;try{step(s,u)}catch{rejected=true}check(id,rejected,{rejected})}
 const g=createGate();g.ingest(frame(),10);check("STALE_QUERY",g.query("CAP-1","SESSION-1","oxygenation_proxy",14).status==="UNKNOWN",{});check("FUTURE_FRAME",createGate().ingest(frame(1,{simulation_time:12}),10).status==="UNKNOWN",{});
 const c=createGate();c.ingest(frame(),10);c.ingest(frame(2,{source_id:"SYN-SENSOR-B",value_or_unknown:0.8}),10);check("CONFLICT_NOT_CLEARANCE",c.query("CAP-1","SESSION-1","oxygenation_proxy",10).status==="UNKNOWN",{});
 check("BUZZ_PROJECTION",JSON.stringify(g.buzz({status:"OBSERVED_SYNTHETIC",simulation_only:true,actuator_command:"bad",patient_id:"placeholder"}))===JSON.stringify({status:"OBSERVED_SYNTHETIC",simulation_only:true,authority:"READ_ONLY"}),{});
 check("IDENTITY_IN_VALUE",createGate().ingest(frame(1,{value_or_unknown:"SYNTHETIC_PRIVATE_PLACEHOLDER"}),10).status==="REFUSED",{});
 check("SOURCE_WRONG_HASH",g.sourceCheck("0".repeat(40),"1".repeat(40)).status==="QUARANTINE_SIMULATED",{});
 check("NO_MODEL_TO_CLINICAL",g.review("SIMULATION_CLINICAL").status==="REFUSED",{});
 return cases;
}
const cases=runContract(), adversarial=runAdversarial();
console.log(JSON.stringify({cases,adversarial},null,2));
if(cases.some(x=>!x.pass)||adversarial.some(x=>!x.pass)) process.exitCode=1;
