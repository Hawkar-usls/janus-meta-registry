function exact(x,keys){return x!==null&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===keys.slice().sort().join(",")}

function nat(x){return Number.isSafeInteger(x)&&x>=0&&x<=100000000}

function init(){
 const cell=()=>({frequency:80,coverage:80,coordination:80,barrier:80,permeability:20,reserve:30,water:80,mucin:10,solids:10});
 const pool=(p,c)=>({PB:p,PM:0,CB:c,CM:0,T:0,S:0,G:0,E:0,input:0,initial:p+c});
 return {tick:0,cells:{P1:cell(),P2:cell(),C1:cell(),C2:cell()},species:{A:pool(20,10),B:pool(10,5)},ledger:{waterIn:0,waterOut:0,mucinSynth:0,mucinOut:0,solidsIn:0,solidsOut:0}};
}

function check(s){
 if(!exact(s,["tick","cells","species","ledger"])||!nat(s.tick)||!exact(s.cells,["P1","P2","C1","C2"])||!exact(s.species,["A","B"])||!exact(s.ledger,["waterIn","waterOut","mucinSynth","mucinOut","solidsIn","solidsOut"])||!Object.values(s.ledger).every(nat))throw Error("shape");
 for(const c of Object.values(s.cells)){if(!exact(c,["frequency","coverage","coordination","barrier","permeability","reserve","water","mucin","solids"])||!Object.values(c).every(nat)||["frequency","coverage","coordination","barrier","permeability"].some(k=>c[k]>100))throw Error("cell")}
 for(const q of Object.values(s.species)){if(!exact(q,["PB","PM","CB","CM","T","S","G","E","input","initial"])||!Object.values(q).every(nat)||["PB","PM","CB","CM","T","S","G","E"].reduce((a,k)=>a+q[k],0)!==q.initial+q.input)throw Error("species ledger")}
 const cs=Object.values(s.cells),l=s.ledger,sum=k=>cs.reduce((a,c)=>a+c[k],0);
 if(sum("water")+l.waterOut!==320+l.waterIn||sum("mucin")+sum("reserve")+l.mucinOut!==160+l.mucinSynth||sum("solids")+l.solidsOut!==40+l.solidsIn)throw Error("background ledger");
 return true;
}

function flux(){return {edges:[],cells:[],mucus:[]}}

function step(s,f){
 check(s);if(!exact(f,["edges","cells","mucus"])||![f.edges,f.cells,f.mucus].every(Array.isArray))throw Error("flux");
 const n=JSON.parse(JSON.stringify(s));n.tick++;
 const edges=["IN>PB","IN>CB","PB>PM","PM>PB","CB>CM","CM>CB","PM>CM","PM>T","CM>T","CM>G","CM>E","T>S","S>E","G>E"];
 // Each edge executed in explicit ordered sequence. No physical timing or rate.
 for(const e of f.edges){if(!exact(e,["species","from","to","amount"])||!Object.hasOwn(n.species,e.species)||!edges.includes(e.from+">"+e.to)||!nat(e.amount))throw Error("edge");
 const q=n.species[e.species];if(e.from==="IN")q.input+=e.amount;else{if(q[e.from]<e.amount)throw Error("overdraw");q[e.from]-=e.amount}q[e.to]+=e.amount}
 for(const x of f.cells){if(!exact(x,["cell","metric","delta"])||!Object.hasOwn(n.cells,x.cell)||!["frequency","coverage","coordination","barrier","permeability"].includes(x.metric)||!Number.isSafeInteger(x.delta)||Math.abs(x.delta)>100)throw Error("functional flux");n.cells[x.cell][x.metric]+=x.delta}
 for(const x of f.mucus){if(!exact(x,["cell","kind","amount"])||!Object.hasOwn(n.cells,x.cell)||!nat(x.amount))throw Error("mucus flux");const c=n.cells[x.cell],l=n.ledger,a=x.amount;
 if(x.kind==="waterIn"){c.water+=a;l.waterIn+=a}else if(x.kind==="waterOut"){c.water-=a;l.waterOut+=a}else if(x.kind==="synth"){c.reserve+=a;l.mucinSynth+=a}else if(x.kind==="secrete"){c.reserve-=a;c.mucin+=a}else if(x.kind==="mucinOut"){c.mucin-=a;l.mucinOut+=a}else if(x.kind==="solidsIn"){c.solids+=a;l.solidsIn+=a}else if(x.kind==="solidsOut"){c.solids-=a;l.solidsOut+=a}else throw Error("kind");if(!Object.values(c).every(nat))throw Error("mucus overdraw")}
 check(n);return n;
}

function observe(s){
 check(s);const regions={};for(const region of ["P","C"]){const cs=[s.cells[region+"1"],s.cells[region+"2"]];regions[region]={};for(const k of ["frequency","coverage","coordination","barrier","permeability","reserve"]){regions[region][k]={mean:(cs[0][k]+cs[1][k])/2,min:Math.min(cs[0][k],cs[1][k]),max:Math.max(cs[0][k],cs[1][k])}}}
 const sum=keys=>Object.values(s.species).reduce((a,q)=>a+keys.reduce((b,k)=>b+q[k],0),0);
 return {tick:s.tick,regions,airway:sum(["PB","PM","CB","CM"]),mobile:sum(["PM","CM"]),internal:sum(["T","S","G"]),external:sum(["E"]),retained:sum(["PB","PM","CB","CM","T","S","G"])};
}

function gate(b,history){
 const hold=reason=>({status:"HOLD",reason,causality:"NOT_IDENTIFIABLE",authority:false,learning:false});
 if(!Array.isArray(history)||history.length<3)return hold("MISSING_WINDOW");
 try{check(b)}catch{return hold("INVALID_BASELINE")}
 let cur=b;
 for(const f of history){let next;try{next=step(cur,f)}catch{return hold("INVALID_TRANSITION")}
 for(const k of ["A","B"]){const a=b.species[k],q=next.species[k];if(["T","S","G"].some(z=>q[z]>a[z]))return hold("INTERNAL_REDISTRIBUTION");
 if(q.PB+q.PM>a.PB+a.PM||q.CB+q.CM>a.CB+a.CM)return hold("REGIONAL_WORSENING");
 if(q.PM>a.PM||q.CM>a.CM)return hold("MOBILE_FRACTION_INCREASE");
 if(q.initial+q.input-q.E>a.initial+a.input-a.E)return hold("SPECIES_WORSENING")}
 for(const k of Object.keys(b.cells)){const a=b.cells[k],c=next.cells[k];if(["frequency","coverage","coordination","barrier","reserve"].some(z=>c[z]<a[z])||c.permeability>a.permeability)return hold("LOCAL_FUNCTION_WORSENING");
 const ad=a.mucin+a.solids,cd=c.mucin+c.solids;if((ad+a.water===0)||(cd+c.water===0)||ad*(cd+c.water)!==cd*(ad+a.water))return hold("HYDRATION_UNRESOLVED")}
 if(observe(next).retained>=observe(b).retained)return hold("NO_NET_REDUCTION");cur=next;
 }
 return {status:"CONDITIONAL_SYNTHETIC_PATTERN",reason:"REPLAYED_EXACT_FIXTURE_FLUXES",causality:"NOT_IDENTIFIABLE",authority:false,learning:false};
}
export {init,check,flux,step,observe,gate};
