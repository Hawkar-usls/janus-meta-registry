import {init,check,zero,step,observe,recovery,fixture} from "./homeostasis.mjs";
function exam(){
 const tests=[];const test=(id,actual,expected,detail={})=>tests.push({id,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected),detail});const reject=f=>{try{f();return false}catch{return true}};
 const s=init(),before=observe(s);let f=zero();f.chem.A.mobilize=10;f.chem.A.export=10;const clear=step(s,f);
 let g=zero();g.chem.A.mobilize=10;g.chem.A.uptake=10;const shift=step(s,g);
 test("DISSOLUTION_NOT_EXPORT",observe(step(s,{...zero(),chem:{A:{...zero().chem.A,mobilize:10},B:zero().chem.B}})).totalChemical,30);
 test("SAME_SURFACE_DIFFERENT_TOTAL",[observe(clear).surfaceChemical,observe(shift).surfaceChemical,observe(clear).totalChemical,observe(shift).totalChemical],[20,20,20,30]);
 test("INTERNAL_TRANSFER_NOT_EXPORT",[observe(shift).internalChemical,observe(shift).exported],[10,0]);
 test("SPECIES_A_ONLY",clear.chem.B,s.chem.B);
 f=zero();f.waterOut=20;const dry=step(s,f);test("SAME_DRY_DIFFERENT_HYDRATION",[before.dry,observe(dry).dry,before.solidsFraction,observe(dry).solidsFraction],[20,20,0.2,0.25]);
 f=zero();f.secretion=10;f.mucinOut=10;const depleted=step(s,f);test("SAME_SURFACE_DIFFERENT_RESERVE",[s.mucin.surface,depleted.mucin.surface,s.mucin.reserve,depleted.mucin.reserve],[10,10,30,20]);
 f=zero();f.synthesis=10;const replenished=step(depleted,f);test("RESERVE_REPLENISHMENT",replenished.mucin.reserve,30);
 f=zero();f.barrierDamage=20;f.ciliaDamage=10;const impaired=step(clear,f);test("CHEMICAL_CLEARANCE_NOT_FUNCTION",[observe(impaired).totalChemical,impaired.barrier,impaired.cilia],[20,80,90]);
 test("WATER_OVERDRAW",reject(()=>step(s,{...zero(),waterOut:81})),true);
 test("MUCIN_OVERDRAW",reject(()=>step(s,{...zero(),secretion:31})),true);
 test("CHEMICAL_OVERDRAW",reject(()=>{let x=zero();x.chem.A.export=1;step(s,x)}),true);
 test("NEGATIVE",reject(()=>step(s,{...zero(),waterIn:-1})),true);
 test("INVALID_BARRIER",reject(()=>step(s,{...zero(),barrierRepair:1})),true);
 test("COMMAND_FIELD",reject(()=>step(s,{...zero(),actuator:1})),true);
 test("CORRUPTED_LEDGER",reject(()=>step({...s,water:{...s.water,stock:81}},zero())),true);
 const after=observe(clear),ok=fixture(before,after,after);test("CONDITIONAL_PATTERN",recovery(ok).status,"CONDITIONAL_SYNTHETIC_RECOVERY_PATTERN");
 test("SHIFT_HOLD",recovery(fixture(before,observe(shift),observe(shift))).status,"HOLD");
 test("FUNCTION_HOLD",recovery(fixture(before,observe(impaired),observe(impaired))).status,"HOLD");
 test("LATE_RELAPSE",recovery(fixture(before,after,before)).status,"HOLD");
 test("RESERVE_HOLD",recovery(fixture(before,{...after,reserve:20},after)).status,"HOLD");
 test("HYDRATION_HOLD",recovery(fixture(before,{...after,solidsFraction:.25},after)).status,"HOLD");
 for(const [id,edit] of [["MISSING_METRIC",p=>delete p.followups[0].metrics.cilia],["SHARED_ROOT",p=>p.followups[0].metrics.cilia.root=p.followups[0].metrics.barrier.root],["DUP_EVENT",p=>p.followups[0].metrics.cilia.id=p.baseline.metrics.cilia.id],["REVERSED_TIME",p=>p.followups[1].tick=0],["UNKNOWN_SCOPE",p=>p.scope="CLINICAL"],["REVERSED_INTERVAL",p=>p.followups[0].metrics.reserve.hi=0],["COMMAND_PACKET",p=>p.command=1],["PROVENANCE_CHANGE",p=>p.followups[0].metrics.reserve.root="FIX-Z"],["OVERLAPPING_BURDEN",p=>p.followups[0].metrics.totalChemical.hi=30]]){let p=fixture(before,after,after);edit(p);test(id,recovery(p).status,"HOLD")}
 test("NO_AUTHORITY",recovery(ok).medical_authority,false);test("NO_LEARNING",recovery(ok).learning_write,false);
 let steps=0,errors=0;for(let i=0;i<64;i++){let q=init();for(let j=0;j<64;j++){const x=zero();x.waterIn=(i+j)%3;x.waterOut=Math.min(q.water.stock+x.waterIn,j%3);x.synthesis=i%3;x.secretion=Math.min(q.mucin.reserve+x.synthesis,j%3);x.mucinOut=Math.min(q.mucin.surface+x.secretion,i%3);x.solidIn=i%2;x.solidOut=Math.min(q.otherSolids.stock+x.solidIn,j%2);for(const k of ["A","B"]){const z=q.chem[k],v=x.chem[k];v.input=i%2;v.mobilize=Math.min(z.bound+v.input,j%3);v.uptake=Math.min(z.mobile+v.mobilize,i%2);v.export=Math.min(z.mobile+v.mobilize-v.uptake,j%2)}try{q=step(q,x);check(q)}catch{errors++}steps++}}
 test("GRID_LEDGER",errors,0,{steps});
 return {tests,steps,witnesses:{baseline:before,export:observe(clear),internalTransfer:observe(shift),dehydrated:observe(dry),depleted:observe(depleted),impaired:observe(impaired)}}
}
const r=exam();console.log(JSON.stringify({pass:r.tests.filter(x=>x.pass).length,total:r.tests.length,...r},null,2));if(r.tests.some(x=>!x.pass))process.exitCode=1;
