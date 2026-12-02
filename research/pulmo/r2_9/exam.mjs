import {init,check,flux,step,observe,gate} from "./multiscale.mjs";
function exam(){
 const rows=[];const test=(id,a,e,detail={})=>rows.push({id,actual:a,expected:e,pass:JSON.stringify(a)===JSON.stringify(e),detail});const fail=f=>{try{f();return false}catch{return true}};
 const b=init(),f=flux(),edge=(from,to,amount,species="A")=>({species,from,to,amount});
 f.edges=[edge("CB","CM",5),edge("CM","E",5)];const cleared=step(b,f);
 const t=flux();t.edges=[edge("CB","CM",5),edge("CM","T",5)];const tissue=step(b,t);
 const m=flux();m.edges=[edge("CB","CM",5)];const mobile=step(b,m);
 test("MOBILIZE_NOT_EXPORT",[observe(mobile).mobile,observe(mobile).retained,observe(mobile).external],[5,45,0]);
 test("EQUAL_AIRWAY_DIFFERENT_TOTAL",[observe(cleared).airway,observe(tissue).airway,observe(cleared).retained,observe(tissue).retained],[40,40,40,45]);
 test("SPECIES_ISOLATION",cleared.species.B,b.species.B);
 const sys=flux();sys.edges=[edge("T","S",5)];const system=step(tissue,sys);test("SYSTEMIC_INTERNAL",[observe(system).internal,observe(system).retained],[5,45]);
 const ex=flux();ex.edges=[edge("S","E",5)];test("EXTERNAL_EXIT",observe(step(system,ex)).retained,40);
 const reb=flux();reb.edges=[edge("CM","CB",5)];test("REBIND",step(mobile,reb).species.A,b.species.A);
 const masked=flux();masked.cells=[{cell:"P1",metric:"coverage",delta:-20},{cell:"P2",metric:"coverage",delta:20}];const hidden=step(cleared,masked);
 test("MEAN_MASKS_LOCAL_DAMAGE",[observe(cleared).regions.P.coverage.mean,observe(hidden).regions.P.coverage.mean,observe(hidden).regions.P.coverage.min],[80,80,60]);
 test("MASKED_DAMAGE_HOLD",gate(b,[f,masked,flux()]).reason,"LOCAL_FUNCTION_WORSENING");
 const perm=flux();perm.cells=[{cell:"P1",metric:"permeability",delta:10}];test("BARRIER_PROXY_INDEPENDENT",[step(b,perm).cells.P1.barrier,step(b,perm).cells.P1.permeability],[80,30]);
 test("PERMEABILITY_HOLD",gate(b,[f,perm,flux()]).reason,"LOCAL_FUNCTION_WORSENING");
 test("CONDITIONAL",gate(b,[f,flux(),flux()]).status,"CONDITIONAL_SYNTHETIC_PATTERN");
 test("MISSING_WINDOW",gate(b,[f]).status,"HOLD");
 test("TISSUE_HOLD",gate(b,[t,flux(),flux()]).reason,"INTERNAL_REDISTRIBUTION");
 test("MOBILE_HOLD",gate(b,[m,flux(),flux()]).reason,"MOBILE_FRACTION_INCREASE");
 const late=flux();late.edges=[edge("IN","CB",5)];test("LATE_RELAPSE",gate(b,[f,flux(),late]).status,"HOLD");
 const hyd=flux();hyd.mucus=[{cell:"P1",kind:"waterOut",amount:1}];test("HYDRATION_HOLD",gate(b,[f,hyd,flux()]).reason,"HYDRATION_UNRESOLVED");
 const reserve=flux();reserve.mucus=[{cell:"P1",kind:"secrete",amount:1},{cell:"P1",kind:"mucinOut",amount:1}];test("RESERVE_HOLD",gate(b,[f,reserve,flux()]).reason,"LOCAL_FUNCTION_WORSENING");
 for(const [id,e] of [["OVERDRAW",edge("CB","CM",11)],["NEGATIVE",edge("CB","CM",-1)],["INVALID_EDGE",edge("PB","E",1)],["UNKNOWN_SPECIES",edge("CB","CM",1,"X")],["FLOAT",edge("CB","CM",.5)]])test(id,fail(()=>step(b,{...flux(),edges:[e]})),true);
 test("COMMAND_FIELD",fail(()=>step(b,{...flux(),command:1})),true);
 test("BAD_LEDGER",fail(()=>step({...b,ledger:{...b.ledger,waterIn:1}},flux())),true);
 test("FUNCTION_OVERFLOW",fail(()=>step(b,{...flux(),cells:[{cell:"P1",metric:"coverage",delta:21}]})),true);
 test("NO_AUTHORITY",gate(b,[f,flux(),flux()]).authority,false);test("NO_LEARNING",gate(b,[f,flux(),flux()]).learning,false);
 // All feasible hidden allocations with fixed total and observed airway. Different external counts yield different retained burdens.
 const states=[];for(let tissue=0;tissue<=5;tissue++)for(let systemic=0;systemic<=5-tissue;systemic++)for(let gut=0;gut<=5-tissue-systemic;gut++){const external=5-tissue-systemic-gut;states.push({tissue,systemic,gut,external,retained:40+tissue+systemic+gut})}
 test("OBSERVABILITY_RANGE",[Math.min(...states.map(x=>x.retained)),Math.max(...states.map(x=>x.retained))],[40,45],{allocations:states.length});
 test("EXTERNAL_WITNESS_RANGE",[...new Set(states.filter(x=>x.external===5).map(x=>x.retained))],[40]);
 let steps=0,errors=0;for(let i=0;i<64;i++){let s=init();for(let j=0;j<64;j++){const x=flux();for(const k of ["A","B"]){const q=s.species[k],a=Math.min(q.PB,j%3),b=Math.min(q.CB,i%3);x.edges.push(edge("PB","PM",a,k),edge("CB","CM",b,k),edge("PM","CM",Math.min(q.PM+a,i%2),k),edge("CM","E",Math.min(q.CM+b,j%2),k))}x.mucus.push({cell:"P1",kind:"synth",amount:i%2},{cell:"P1",kind:"secrete",amount:Math.min(s.cells.P1.reserve+i%2,j%2)});try{s=step(s,x)}catch{errors++}steps++}}
 test("GRID_LEDGER",errors,0,{steps});
 return {rows,steps,witnesses:{baseline:observe(b),cleared:observe(cleared),tissue:observe(tissue),mobile:observe(mobile),masked:observe(hidden)},observability:{allocations:states.length,retainedRange:[40,45]}};
}
const r=exam();console.log(JSON.stringify({pass:r.rows.filter(x=>x.pass).length,total:r.rows.length,...r},null,2));if(r.rows.some(x=>!x.pass))process.exitCode=1;
