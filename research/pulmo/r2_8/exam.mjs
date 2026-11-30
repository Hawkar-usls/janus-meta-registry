import {init,check,flux,step,observe,assess} from "./systemic.mjs";
function exam(){
 const rows=[];const test=(id,a,e,detail={})=>rows.push({id,actual:a,expected:e,pass:JSON.stringify(a)===JSON.stringify(e),detail});const fails=f=>{try{f();return false}catch{return true}};
 const s=init(),o=observe(s),f=flux();f.chem.A.externalC=5;const clear=step(s,f);
 const g=flux();g.chem.A.uptakeC=5;const tissue=step(s,g);
 const h=flux();h.chem.A.swallow=5;const gut=step(s,h);
 const v=flux();v.chem.A.toSystemic=5;const sys=step(tissue,v);
 test("BASELINE",o.retained,45);
 test("SURFACE_EQUIVALENT",[observe(clear).airway,observe(tissue).airway,observe(gut).airway],[40,40,40]);
 test("TOTAL_DISTINCT",[observe(clear).retained,observe(tissue).retained,observe(gut).retained],[40,45,45]);
 test("SYSTEMIC_NOT_EXPORT",[observe(sys).systemic,observe(sys).external,observe(sys).retained],[5,0,45]);
 const j=flux();j.chem.A.externalGut=5;test("GUT_EXIT",observe(step(gut,j)).retained,40);
 const l=flux();l.chem.A.externalSystemic=5;test("SYSTEMIC_EXIT",observe(step(sys,l)).retained,40);
 test("SPECIES_ISOLATION",clear.chem.B,s.chem.B);
 const m=flux();m.chem.A.movePC=5;m.waterPC=5;m.mucinPC=2;m.solidsPC=1;const move=step(s,m);
 test("TRANSFER_NOT_EXIT",observe(move).external,0);
 test("TRANSFER_PARTICLES",[move.chem.A.P,move.chem.A.C],[15,15]);
 test("TRANSFER_WATER",[move.regions.P.water,move.regions.C.water],[75,85]);
 test("TRANSFER_MUCIN",[move.regions.P.mucin,move.regions.C.mucin],[8,12]);
 test("TRANSFER_SOLIDS",[move.regions.P.solids,move.regions.C.solids],[9,11]);
 const c=flux();c.regions.P.coverageDelta=-50;const cil=step(s,c);
 test("SAME_FREQUENCY_DIFFERENT_PROXY",[o.regions.P.frequency,observe(cil).regions.P.frequency,o.regions.P.transportProxy,observe(cil).regions.P.transportProxy],[100,100,1,.5]);
 test("CILIA_NOT_BARRIER",cil.regions.P.barrier,100);
 const b=flux();b.regions.P.barrierDelta=-20;const bar=step(clear,b);
 test("BARRIER_NOT_CILIA",[bar.regions.P.barrier,bar.regions.P.frequency],[80,100]);
 const rec=flux();rec.regions.P.barrierDelta=20;test("BARRIER_RECOVERY_INDEPENDENT",step(bar,rec).regions.P.barrier,100);
 const continue3=x=>[x,step(x,flux()),step(step(x,flux()),flux())];
 test("CONDITIONAL_PATTERN",assess(s,continue3(clear)).status,"CONDITIONAL_SYNTHETIC_PATTERN");
 test("TISSUE_HOLD",assess(s,continue3(tissue)).reason,"INTERNAL_REDISTRIBUTION");
 test("GUT_HOLD",assess(s,continue3(gut)).reason,"INTERNAL_REDISTRIBUTION");
 test("MISSING_WINDOW",assess(s,[clear]).status,"HOLD");
 test("GAP",assess(s,[clear,step(step(clear,flux()),flux()),step(step(step(clear,flux()),flux()),flux())]).reason,"GAP_OR_REPLAY");
 const relapse=flux();relapse.chem.A.inputC=5;const late=step(step(clear,flux()),relapse);test("LATE_RELAPSE",assess(s,[clear,step(clear,flux()),late]).status,"HOLD");
 const damage=flux();damage.regions.P.coordinationDelta=-30;const impaired=step(clear,damage);test("REGIONAL_DAMAGE",assess(s,[clear,impaired,step(impaired,flux())]).reason,"REGIONAL_FUNCTION_WORSENING");
 test("BARRIER_HOLD",assess(s,[clear,bar,step(bar,flux())]).reason,"REGIONAL_FUNCTION_WORSENING");
 const hyd=flux();hyd.regions.P.waterOut=10;const dehydrated=step(clear,hyd);test("HYDRATION_HOLD",assess(s,[clear,dehydrated,step(dehydrated,flux())]).reason,"HYDRATION_UNRESOLVED");
 const inv=flux();inv.chem.B.inputP=1;const worse=step(clear,inv);test("SPECIES_WORSENING",assess(s,[clear,worse,step(worse,flux())]).status,"HOLD");
 for(const [id,edit] of [["NEGATIVE",x=>x.waterPC=-1],["OVERDRAW",x=>x.chem.A.uptakeP=21],["SYSTEMIC_OVERDRAW",x=>x.chem.A.externalSystemic=1],["GUT_OVERDRAW",x=>x.chem.A.externalGut=1],["WATER_OVERDRAW",x=>x.waterPC=81],["MUCIN_OVERDRAW",x=>x.mucinPC=11],["FUNCTION_OVERFLOW",x=>x.regions.P.frequencyDelta=1],["COMMAND",x=>x.actuator=1]]){const x=flux();edit(x);test(id,fails(()=>step(s,x)),true)}
 test("CORRUPT_LEDGER",fails(()=>step({...s,ledger:{...s.ledger,waterIn:1}},flux())),true);
 test("NO_AUTHORITY",assess(s,continue3(clear)).medical,false);test("NO_LEARNING",assess(s,continue3(clear)).learning,false);
 let steps=0,errors=0;for(let i=0;i<64;i++){let q=init();for(let k=0;k<64;k++){const x=flux();for(const name of ["A","B"]){const a=q.chem[name],p=x.chem[name];p.inputP=i%2;p.movePC=Math.min(a.P+p.inputP,k%3);p.uptakeP=Math.min(a.P+p.inputP-p.movePC,i%3);p.uptakeC=Math.min(a.C,k%2);p.swallow=Math.min(a.C-p.uptakeC,i%2);p.externalC=Math.min(a.C-p.uptakeC-p.swallow,k%3);p.toSystemic=Math.min(a.tissue,k%3);p.externalGut=Math.min(a.gut,i%2);p.externalSystemic=Math.min(a.systemic,k%2)}x.regions.P.synth=i%2;x.regions.P.secrete=Math.min(q.regions.P.reserve+x.regions.P.synth,k%2);x.mucinPC=Math.min(q.regions.P.mucin+x.regions.P.secrete,k%2);x.waterPC=Math.min(q.regions.P.water,i%2);try{q=step(q,x)}catch{errors++}steps++}}
 test("GRID_LEDGER",errors,0,{steps});
 return {rows,steps,witnesses:{baseline:o,external:observe(clear),tissue:observe(tissue),gut:observe(gut),systemic:observe(sys),cilia:observe(cil)}};
}
const r=exam();console.log(JSON.stringify({pass:r.rows.filter(x=>x.pass).length,total:r.rows.length,...r},null,2));if(r.rows.some(x=>!x.pass))process.exitCode=1;
