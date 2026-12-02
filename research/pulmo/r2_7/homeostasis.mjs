function exact(x,ks){return x!==null&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===[...ks].sort().join(",")}

function uint(x){return Number.isSafeInteger(x)&&x>=0&&x<=1000000000}

function init(){
 return {t:0,water:{stock:80,initial:80,input:0,export:0,other:0},mucin:{surface:10,reserve:30,initial:40,synthesis:0,export:0},otherSolids:{stock:10,initial:10,input:0,export:0},chem:{A:{bound:20,mobile:0,internal:0,initial:20,input:0,export:0},B:{bound:10,mobile:0,internal:0,initial:10,input:0,export:0}},barrier:100,cilia:100};
}

function check(s){
 if(!exact(s,["t","water","mucin","otherSolids","chem","barrier","cilia"])||!uint(s.t)||!uint(s.barrier)||s.barrier>100||!uint(s.cilia)||s.cilia>100)throw Error("state");
 if(!exact(s.water,["stock","initial","input","export","other"])||!exact(s.mucin,["surface","reserve","initial","synthesis","export"])||!exact(s.otherSolids,["stock","initial","input","export"])||!exact(s.chem,["A","B"]))throw Error("shape");
 const w=s.water,m=s.mucin,o=s.otherSolids;
 for(const x of [w,m,o,...Object.values(s.chem)])if(!Object.values(x).every(uint))throw Error("inventory");
 if(w.stock+w.export+w.other!==w.initial+w.input||m.surface+m.reserve+m.export!==m.initial+m.synthesis||o.stock+o.export!==o.initial+o.input)throw Error("ledger");
 for(const q of Object.values(s.chem)){if(!exact(q,["bound","mobile","internal","initial","input","export"])||q.bound+q.mobile+q.internal+q.export!==q.initial+q.input)throw Error("chemical ledger")}
 return true;
}

function zero(){return {waterIn:0,waterOut:0,waterOther:0,synthesis:0,secretion:0,mucinOut:0,solidIn:0,solidOut:0,barrierDamage:0,barrierRepair:0,ciliaDamage:0,ciliaRepair:0,chem:{A:{input:0,mobilize:0,rebind:0,uptake:0,export:0},B:{input:0,mobilize:0,rebind:0,uptake:0,export:0}}}}

function step(s,f){
 check(s);if(!exact(f,Object.keys(zero()))||!exact(f.chem,["A","B"]))throw Error("flux schema");
 for(const [k,v] of Object.entries(f))if(k!=="chem"&&!uint(v))throw Error("flux");
 const n=JSON.parse(JSON.stringify(s));n.t++;
 const w=n.water,m=n.mucin,o=n.otherSolids;
 if(f.waterOut+f.waterOther>w.stock+f.waterIn||f.secretion>m.reserve+f.synthesis||f.mucinOut>m.surface+f.secretion||f.solidOut>o.stock+f.solidIn)throw Error("overdraw");
 w.stock+=f.waterIn-f.waterOut-f.waterOther;w.input+=f.waterIn;w.export+=f.waterOut;w.other+=f.waterOther;
 m.reserve+=f.synthesis-f.secretion;m.surface+=f.secretion-f.mucinOut;m.synthesis+=f.synthesis;m.export+=f.mucinOut;
 o.stock+=f.solidIn-f.solidOut;o.input+=f.solidIn;o.export+=f.solidOut;
 for(const k of ["A","B"]){const q=n.chem[k],x=f.chem[k];if(!exact(x,["input","mobilize","rebind","uptake","export"])||!Object.values(x).every(uint))throw Error("chemical flux");
 if(x.mobilize>q.bound+x.input||x.rebind+x.uptake+x.export>q.mobile+x.mobilize)throw Error("chemical overdraw");
 q.bound+=x.input-x.mobilize+x.rebind;q.mobile+=x.mobilize-x.rebind-x.uptake-x.export;q.internal+=x.uptake;q.input+=x.input;q.export+=x.export}
 for(const [k,damage,repair] of [["barrier",f.barrierDamage,f.barrierRepair],["cilia",f.ciliaDamage,f.ciliaRepair]]){if(damage>n[k]||repair>100-(n[k]-damage))throw Error("functional proxy bounds");n[k]+=repair-damage}
 check(n);return n;
}

function observe(s){
 check(s);const dry=s.mucin.surface+s.otherSolids.stock,wet=dry+s.water.stock;
 return {wet,dry,solidsFraction:wet?dry/wet:null,reserve:s.mucin.reserve,barrier:s.barrier,cilia:s.cilia,surfaceChemical:Object.values(s.chem).reduce((a,q)=>a+q.bound+q.mobile,0),internalChemical:Object.values(s.chem).reduce((a,q)=>a+q.internal,0),totalChemical:Object.values(s.chem).reduce((a,q)=>a+q.bound+q.mobile+q.internal,0),exported:Object.values(s.chem).reduce((a,q)=>a+q.export,0)};
}

function recovery(packet){
 // Conservative synthetic descriptive gate. This is NOT a clinical score.
 const hold=reason=>({status:"HOLD",reason,causality:"NOT_IDENTIFIABLE",medical_authority:false,learning_write:false});
 if(!exact(packet,["baseline","followups","scope"])||packet.scope!=="SYNTHETIC_FIXTURE"||!Array.isArray(packet.followups)||packet.followups.length!==2)return hold("SCHEMA");
 const metrics=["totalChemical","internalChemical","reserve","barrier","cilia","solidsFraction"],seen=new Set();
 function valid(row){
 if(!exact(row,["tick","metrics"])||!uint(row.tick)||!exact(row.metrics,metrics))return false;
 const roots=new Set();
 for(const k of metrics){const w=row.metrics[k];if(!exact(w,["lo","hi","root","id"])||!Number.isFinite(w.lo)||!Number.isFinite(w.hi)||w.lo<0||w.hi<w.lo||w.hi>(k==="solidsFraction"?1:k==="barrier"||k==="cilia"?100:1000000000)||typeof w.root!=="string"||!/^FIX-[A-Z]+$/.test(w.root)||roots.has(w.root)||typeof w.id!=="string"||!/^EV-[0-9]+$/.test(w.id)||seen.has(w.id))return false;roots.add(w.root);seen.add(w.id)}
 return true;
 }
 const b=packet.baseline,[a,c]=packet.followups;if(!valid(b)||!valid(a)||!valid(c)||!(b.tick<a.tick&&a.tick<c.tick))return hold("MISSING_CONFLICTING_OR_NON_TEMPORAL");
 for(const k of metrics)if(a.metrics[k].root!==b.metrics[k].root||c.metrics[k].root!==b.metrics[k].root)return hold("PROVENANCE_CHANGED");
 for(const row of [a,c]){
 if(row.metrics.totalChemical.hi>=b.metrics.totalChemical.lo)return hold("BURDEN_NOT_RESOLVED");
 if(row.metrics.internalChemical.hi>b.metrics.internalChemical.lo)return hold("INTERNAL_TRANSFER_NOT_EXCLUDED");
 for(const k of ["reserve","barrier","cilia"])if(row.metrics[k].lo<b.metrics[k].hi)return hold("FUNCTION_NOT_PRESERVED");
 // Conservative requirement: the followup solids interval is contained by a predeclared baseline interval.
 if(row.metrics.solidsFraction.lo<b.metrics.solidsFraction.lo||row.metrics.solidsFraction.hi>b.metrics.solidsFraction.hi)return hold("HYDRATION_NOT_RESOLVED");
 }
 return {status:"CONDITIONAL_SYNTHETIC_RECOVERY_PATTERN",reason:"FIXTURE_BOUNDS_ONLY",causality:"NOT_IDENTIFIABLE",medical_authority:false,learning_write:false};
}

function fixture(b,a,c){
 const names=["totalChemical","internalChemical","reserve","barrier","cilia","solidsFraction"];let id=0;
 function row(o,tick){return {tick,metrics:Object.fromEntries(names.map((k,i)=>[k,{lo:o[k],hi:o[k],root:"FIX-"+String.fromCharCode(65+i),id:"EV-"+(++id)}]))}}
 return {scope:"SYNTHETIC_FIXTURE",baseline:row(b,0),followups:[row(a,1),row(c,2)]}
}
export {init,check,zero,step,observe,recovery,fixture};
