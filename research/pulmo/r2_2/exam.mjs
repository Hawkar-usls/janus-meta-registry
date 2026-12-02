import {evolve,classify,projectBuzz} from "./twin.mjs";
function registryFixture(){return new Map([["SYN-A",{metric:"retained_mass_proxy",domain:"CAL-A",error:0.25,active:true}],["SYN-B",{metric:"retained_mass_proxy",domain:"CAL-B",error:0.25,active:true}]])}

function packetFixture(before,after){const mk=(source,epoch,value,n)=>({source,epoch,value,event:"EV-"+n,quality:"VALID",tick:10,unit:"abstract_mass"});return {tick:10,before:[mk("SYN-A","BEFORE",before,1),mk("SYN-B","BEFORE",before,2)],after:[mk("SYN-A","AFTER",after,3),mk("SYN-B","AFTER",after,4)]}}

function exam(){
 const tests=[];const test=(id,expected,actual,detail={})=>tests.push({id,expected,actual,pass:expected===actual,detail});
 const go=(p,r=registryFixture())=>classify(p,r);
 for(const [id,a,b,expected] of [["DECREASE",10,8,"DECREASE"],["INCREASE",10,12,"INCREASE"],["OVERLAP",10,10.2,"UNRESOLVED"],["EQUAL",10,10,"UNRESOLVED"]]){const p=packetFixture(a,b);test(id,expected,go(p).trend,{input:p,output:go(p)})}
 const edits=[
 ["MISSING",p=>p.after.pop()],["STALE",p=>p.after[0].tick=9],["FUTURE",p=>p.after[0].tick=11],["CONFLICT",p=>p.after[0].value=20],["DUPLICATE_EVENT",p=>p.after[0].event=p.before[0].event],["SAME_SOURCE",p=>p.after[1].source="SYN-A"],["UNKNOWN_SOURCE",p=>p.after[1].source="SYN-X"],["WRONG_UNIT",p=>p.after[0].unit="humidity"],["QUALITY_UNKNOWN",p=>p.after[0].quality="UNKNOWN"],["NAN",p=>p.after[0].value=NaN],["NEGATIVE",p=>p.after[0].value=-1],["IDENTITY_FIELD",p=>p.after[0].patient_id="SYN-PLACEHOLDER"],["COMMAND_FIELD",p=>p.actuator_command="SYN-PLACEHOLDER"],["WRONG_EPOCH",p=>p.after[0].epoch="BEFORE"]];
 for(const [id,edit] of edits){const p=packetFixture(10,8);edit(p);const o=go(p);test(id,"UNKNOWN",o.trend,{input:p,output:o})}
 for(const [id,edit] of [["SHARED_CALIBRATION",r=>r.get("SYN-B").domain="CAL-A"],["REVOKED",r=>r.get("SYN-B").active=false],["WRONG_METRIC",r=>r.get("SYN-B").metric="external_humidity"],["INVALID_ERROR",r=>r.get("SYN-A").error=-1]]){const p=packetFixture(10,8),r=registryFixture();edit(r);test(id,"UNKNOWN",go(p,r).trend,{output:go(p,r)})}
 const twinA={initial:10,incoming:0,exported:5,retained:5,bulk:8},twinB={initial:10,incoming:10,exported:5,retained:15,bulk:8};
 test("OBSERVATIONAL_EQUIVALENCE",true,twinA.bulk===twinB.bulk&&twinA.exported===twinB.exported&&twinA.retained<10&&twinB.retained>10,{twinA,twinB});
 const state={bound:10,mobile:0,mucus:0,initial:10,inflow:0,outflow:0},a=evolve(state,{incoming:0,hydration:0.5,transport:0.5,irritation:0}),b=evolve(state,{incoming:0,hydration:0.5,transport:0.5,irritation:1});
 test("MUCUS_AND_PARTICLE_SEPARATION",true,b.bulk_output>b.particle_export&&a.bulk_output!==b.bulk_output,{a,b});
 let steps=0,failed=0,max=0;for(let i=0;i<64;i++){let s={...state};for(let j=0;j<64;j++){const o=evolve(s,{incoming:(i+j)%5,hydration:(i%9)/8,transport:(j%9)/8,irritation:((i+j)%9)/8});s=o.state;const d=Math.abs(s.initial+s.inflow-s.outflow-o.retained);max=Math.max(max,d);steps++;if(d>1e-9||o.retained<0||o.particle_export<0)failed++}}
 test("DYNAMIC_LEDGER",0,failed,{steps,max_abs_residual:max});
 let wrong=0,count=0;for(let a=0;a<=12;a++)for(let b=0;b<=12;b++)for(const x of [-0.25,0,0.25])for(const y of [-0.25,0,0.25]){if(a+x<0||b+y<0)continue;const p=packetFixture(a+x,b+y);const o=go(p);count++;if(o.trend==="DECREASE"&&b>=a||o.trend==="INCREASE"&&b<=a)wrong++}
 test("BOUNDED_ERROR_ORACLE",0,wrong,{cases:count});
 const dishonest=go(packetFixture(10,8));test("FALSE_CALIBRATION_LIMIT","NOT_IDENTIFIABLE",dishonest.cause,{true_before:10,true_after:12,observed_before:10,observed_after:8,output:dishonest,warning:"False attestation can reverse trend; no absolute guarantee."});
 test("BUZZ_PROJECTION","READ_ONLY",projectBuzz(dishonest).authority);test("BUZZ_FORGED_AUTHORITY",null,projectBuzz({...dishonest,authority:true}));test("BUZZ_NO_CAUSE",null,projectBuzz({...dishonest,cause:"THERAPY"}));
 return tests;
}
const tests=exam();console.log(JSON.stringify({pass:tests.filter(x=>x.pass).length,total:tests.length,tests},null,2));if(tests.some(x=>!x.pass))process.exitCode=1;
