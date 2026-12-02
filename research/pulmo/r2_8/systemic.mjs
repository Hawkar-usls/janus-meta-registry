function exact(x,ks){return x!==null&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===[...ks].sort().join(",")}

function u(x){return Number.isSafeInteger(x)&&x>=0&&x<=100000000}

function init(){
 const region=()=>({water:80,mucin:10,reserve:30,solids:10,barrier:100,frequency:100,coverage:100,coordination:100});
 return {tick:0,regions:{P:region(),C:region()},chem:{A:{P:20,C:10,tissue:0,systemic:0,gut:0,external:0,input:0,initial:30},B:{P:10,C:5,tissue:0,systemic:0,gut:0,external:0,input:0,initial:15}},ledger:{waterIn:0,waterOut:0,mucinSynth:0,mucinOut:0,solidsIn:0,solidsOut:0}};
}

function check(s){
 if(!exact(s,["tick","regions","chem","ledger"])||!u(s.tick)||!exact(s.regions,["P","C"])||!exact(s.chem,["A","B"])||!exact(s.ledger,["waterIn","waterOut","mucinSynth","mucinOut","solidsIn","solidsOut"])||!Object.values(s.ledger).every(u))throw Error("shape");
 for(const r of Object.values(s.regions)){if(!exact(r,["water","mucin","reserve","solids","barrier","frequency","coverage","coordination"])||!Object.values(r).every(u)||["barrier","frequency","coverage","coordination"].some(k=>r[k]>100))throw Error("region")}
 for(const c of Object.values(s.chem)){if(!exact(c,["P","C","tissue","systemic","gut","external","input","initial"])||!Object.values(c).every(u)||c.P+c.C+c.tissue+c.systemic+c.gut+c.external!==c.initial+c.input)throw Error("chem ledger")}
 const {P,C}=s.regions,l=s.ledger;
 if(P.water+C.water+l.waterOut!==160+l.waterIn||P.mucin+C.mucin+P.reserve+C.reserve+l.mucinOut!==80+l.mucinSynth||P.solids+C.solids+l.solidsOut!==20+l.solidsIn)throw Error("mucus ledger");
 return true;
}

function flux(){
 const r=()=>({waterIn:0,waterOut:0,synth:0,secrete:0,mucinOut:0,solidsIn:0,solidsOut:0,barrierDelta:0,frequencyDelta:0,coverageDelta:0,coordinationDelta:0});
 const c=()=>({inputP:0,inputC:0,movePC:0,uptakeP:0,uptakeC:0,toSystemic:0,swallow:0,externalC:0,externalGut:0,externalSystemic:0});
 return {regions:{P:r(),C:r()},waterPC:0,mucinPC:0,solidsPC:0,chem:{A:c(),B:c()}};
}

function step(s,f){
 check(s);if(!exact(f,["regions","waterPC","mucinPC","solidsPC","chem"])||!exact(f.regions,["P","C"])||!exact(f.chem,["A","B"])||![f.waterPC,f.mucinPC,f.solidsPC].every(u))throw Error("flux shape");
 const n=JSON.parse(JSON.stringify(s));n.tick++;
 const z=flux();
 for(const k of ["P","C"]){
 const x=f.regions[k],r=n.regions[k],l=n.ledger;
 if(!exact(x,Object.keys(z.regions[k])))throw Error("region flux");
 for(const [a,v] of Object.entries(x)){if(a.endsWith("Delta")?(!Number.isSafeInteger(v)||Math.abs(v)>100):!u(v))throw Error("invalid flux")}
 if(x.waterOut>r.water+x.waterIn||x.secrete>r.reserve+x.synth||x.mucinOut>r.mucin+x.secrete||x.solidsOut>r.solids+x.solidsIn)throw Error("regional overdraw");
 r.water+=x.waterIn-x.waterOut;r.reserve+=x.synth-x.secrete;r.mucin+=x.secrete-x.mucinOut;r.solids+=x.solidsIn-x.solidsOut;
 l.waterIn+=x.waterIn;l.waterOut+=x.waterOut;l.mucinSynth+=x.synth;l.mucinOut+=x.mucinOut;l.solidsIn+=x.solidsIn;l.solidsOut+=x.solidsOut;
 for(const p of ["barrier","frequency","coverage","coordination"])r[p]+=x[p+"Delta"];
 }
 for(const [k,q] of [["water",f.waterPC],["mucin",f.mucinPC],["solids",f.solidsPC]]){if(q>n.regions.P[k])throw Error("transfer overdraw");n.regions.P[k]-=q;n.regions.C[k]+=q}
 for(const k of ["A","B"]){
 const x=f.chem[k],c=n.chem[k];if(!exact(x,Object.keys(z.chem[k]))||!Object.values(x).every(u))throw Error("chemical flux");
 if(x.movePC+x.uptakeP>c.P+x.inputP||x.uptakeC+x.swallow+x.externalC>c.C+x.inputC||x.toSystemic>c.tissue||x.externalGut>c.gut||x.externalSystemic>c.systemic)throw Error("chemical overdraw");
 c.P+=x.inputP-x.movePC-x.uptakeP;c.C+=x.inputC+x.movePC-x.uptakeC-x.swallow-x.externalC;c.tissue+=x.uptakeP+x.uptakeC-x.toSystemic;c.systemic+=x.toSystemic-x.externalSystemic;c.gut+=x.swallow-x.externalGut;c.external+=x.externalC+x.externalGut+x.externalSystemic;c.input+=x.inputP+x.inputC;
 }
 check(n);return n;
}

function observe(s){
 check(s);const r={};for(const [k,v] of Object.entries(s.regions)){const dry=v.mucin+v.solids,wet=dry+v.water;r[k]={reserve:v.reserve,barrier:v.barrier,frequency:v.frequency,coverage:v.coverage,coordination:v.coordination,transportProxy:v.frequency*v.coverage*v.coordination/1000000,solidsFraction:wet?dry/wet:null}}
 const total=key=>Object.values(s.chem).reduce((a,c)=>a+c[key],0);
 return {tick:s.tick,regions:r,airway:total("P")+total("C"),tissue:total("tissue"),systemic:total("systemic"),gut:total("gut"),external:total("external"),retained:total("P")+total("C")+total("tissue")+total("systemic")+total("gut")};
}

function assess(b,series){
 const hold=reason=>({status:"HOLD",reason,causality:"NOT_IDENTIFIABLE",medical:false,learning:false});
 if(!b||!Array.isArray(series)||series.length<3)return hold("INSUFFICIENT_WINDOW");
 try{check(b);for(const x of series)check(x)}catch{return hold("INVALID_LEDGER")}
 let last=b.tick;const baseline=observe(b);
 for(const x of series){
 if(x.tick!==last+1)return hold("GAP_OR_REPLAY");last=x.tick;
 for(const k of ["A","B"]){const a=b.chem[k],c=x.chem[k];if(c.initial!==a.initial||c.input<a.input||c.external<a.external)return hold("INCONSISTENT_LINEAGE");if(c.tissue>a.tissue||c.systemic>a.systemic||c.gut>a.gut)return hold("INTERNAL_REDISTRIBUTION");if(c.P>a.P||c.C>a.C)return hold("REGIONAL_WORSENING");if(c.P+c.C+c.tissue+c.systemic+c.gut>a.P+a.C+a.tissue+a.systemic+a.gut)return hold("SPECIES_WORSENING")}
 const o=observe(x);if(o.retained>=baseline.retained||o.external<=baseline.external)return hold("NO_EXPORT_WITNESS");
 for(const k of ["P","C"]){const a=baseline.regions[k],c=o.regions[k];if(c.solidsFraction===null||a.solidsFraction===null||Math.abs(c.solidsFraction-a.solidsFraction)>1e-12)return hold("HYDRATION_UNRESOLVED");for(const m of ["reserve","barrier","frequency","coverage","coordination"])if(c[m]<a[m])return hold("REGIONAL_FUNCTION_WORSENING")}
 }
 return {status:"CONDITIONAL_SYNTHETIC_PATTERN",reason:"EXACT_FIXTURE_STATES_ONLY",causality:"NOT_IDENTIFIABLE",medical:false,learning:false};
}
export {init,check,flux,step,observe,assess};
