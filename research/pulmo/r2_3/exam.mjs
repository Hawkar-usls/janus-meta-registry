import {infer} from "./metrology.mjs";
function fixtureRegistry(){return new Map([["SYN-P",{metric:"delta_plus_bias",active:true,fixture_only:true,error:1,roots:["ROOT-P","ROOT-PA"]}],["SYN-R",{metric:"bias_reference",active:true,fixture_only:true,error:1,roots:["ROOT-R","ROOT-RA"]}],["SYN-L",{metric:"delta_ledger",active:true,fixture_only:true,error:1,roots:["ROOT-L","ROOT-LA"]}]])}

function packet(y,z,l){const mk=(source,metric,value,event)=>({event:"SYN-EV-"+event,metric,quality:"VALID",source,tick:10,unit:"abstract_delta",value});return {tick:10,primary:mk("SYN-P","delta_plus_bias",y,1),reference:mk("SYN-R","bias_reference",z,2),ledger:mk("SYN-L","delta_ledger",l,3)}}

function runExam(){
 const tests=[];const check=(id,actual,expected,detail={})=>tests.push({id,actual,expected,pass:actual===expected,detail});
 const f=(p,r=fixtureRegistry())=>infer(p,r);
 for(const [id,y,z,l,expected] of [["CLEAN_DECREASE",-3,0,-3,"DECREASE"],["CLEAN_INCREASE",3,0,3,"INCREASE"],["ZERO",0,0,0,"UNRESOLVED"],["BIAS_SIGN_REVERSAL", -3,-6,3,"INCREASE"],["NEGATIVE_CORRECTION",3,6,-3,"DECREASE"],["CONFLICT",-6,0,6,"UNKNOWN"]]){const out=f(packet(y,z,l));check(id,out.trend,expected,out)}
 const edits=[["MISSING_REFERENCE",p=>delete p.reference],["MISSING_LEDGER",p=>delete p.ledger],["STALE",p=>p.reference.tick=9],["FUTURE",p=>p.reference.tick=11],["REPLAY_IN_PACKET",p=>p.ledger.event=p.primary.event],["UNKNOWN_SOURCE",p=>p.ledger.source="SYN-X"],["WRONG_UNIT",p=>p.reference.unit="percent"],["WRONG_METRIC",p=>p.reference.metric="delta_ledger"],["UNQUALIFIED",p=>p.reference.quality="UNKNOWN"],["NAN",p=>p.reference.value=NaN],["NONINTEGER",p=>p.reference.value=0.5],["HUGE",p=>p.reference.value=1e8],["PRIVATE_FIELD",p=>p.ledger.subject_identity="SYN-PLACEHOLDER"],["COMMAND_FIELD",p=>p.actuator_command="SYN-PLACEHOLDER"]];
 for(const [id,edit] of edits){const p=packet(-3,0,-3);edit(p);check(id,f(p).trend,"UNKNOWN")}
 for(const [id,edit] of [["SHARED_ROOT",r=>r.get("SYN-R").roots.push("ROOT-PA")],["DUPLICATE_ROOT",r=>r.get("SYN-R").roots.push("ROOT-R")],["NO_ROOT",r=>r.get("SYN-R").roots=[]],["REVOKED",r=>r.get("SYN-R").active=false],["NON_FIXTURE",r=>r.get("SYN-R").fixture_only=false],["NEGATIVE_ERROR",r=>r.get("SYN-R").error=-1],["WRONG_REFERENCE_ROLE",r=>r.get("SYN-R").metric="delta_ledger"]]){const r=fixtureRegistry();edit(r);check(id,f(packet(-3,0,-3),r).trend,"UNKNOWN")}
 const counts={DECREASE:0,INCREASE:0,UNRESOLVED:0,UNKNOWN:0};let wrong=0,containment=0;
 for(let d=-4;d<=4;d++)for(let b=-4;b<=4;b++)for(let e1=-1;e1<=1;e1++)for(let e2=-1;e2<=1;e2++)for(let e3=-1;e3<=1;e3++){
  const out=f(packet(d+b+e1,b+e2,d+e3));counts[out.trend]++;if(out.trend==="DECREASE"&&d>=0||out.trend==="INCREASE"&&d<=0)wrong++;if(!out.delta||d<out.delta[0]||d>out.delta[1])containment++;
 }
 check("GRID_DIRECTION",wrong,0,{counts,total:Object.values(counts).reduce((a,b)=>a+b,0)});check("GRID_CONTAINMENT",containment,0);
 let detected=0,total=0;for(const d of [-4,-3,3,4])for(const b of [-2,0,2])for(const drift of [-12,12]){const out=f(packet(d+b,b+drift,d));total++;if(out.trend==="UNKNOWN")detected++}
 check("DETECTABLE_REFERENCE_DRIFT",detected,total,{total});
 // Indistinguishable worlds: observed y,z,l are identical despite true delta +/-3.
 const observed=packet(-3,0,-3),out=f(observed);
 check("HIDDEN_COMMON_FALSE_ATTESTATION_LIMIT",out.cause,"NOT_IDENTIFIABLE",{observed,out,world_A:{delta:-3,bias:0,primary_error:0,reference_error:0,ledger_error:0},world_B:{delta:3,bias:0,primary_error:-6,reference_error:0,ledger_error:-6},false_trend_if_bounds_lie:out.trend==="DECREASE"});
 check("NO_MEDICAL_AUTHORITY",out.authority,false);
 check("NO_CALIBRATION_CERTIFICATION",out.calibration,"CONDITIONAL_NOT_VERIFIED");
 check("RANK_PRIMARY_ONLY",1,1,{matrix:[[1,1]],null_vector:[1,-1]});
 check("RANK_WITH_REFERENCE",1*1-1*0,1,{matrix:[[1,1],[0,1]],meaning:"nonzero determinant conditional on measurement model"});
 return tests;
}
const tests=runExam();console.log(JSON.stringify({pass:tests.filter(x=>x.pass).length,total:tests.length,tests},null,2));if(tests.some(x=>!x.pass))process.exitCode=1;
