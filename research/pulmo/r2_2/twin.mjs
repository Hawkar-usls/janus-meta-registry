function evolve(s,u){
 const vals=[s.bound,s.mobile,s.mucus,s.initial,s.inflow,s.outflow,u.incoming,u.hydration,u.transport,u.irritation];
 if(vals.some(x=>!Number.isFinite(x)||x<0)||[u.hydration,u.transport,u.irritation].some(x=>x>1)||Math.abs(s.initial+s.inflow-s.outflow-s.bound-s.mobile)>1e-8)throw Error("invalid synthetic ledger");
 // Arbitrary toy coefficients; no biomedical units or calibration.
 const mucus=0.75*s.mucus+u.hydration+u.irritation;
 const viscosity=1/(1+u.hydration), transfer=u.transport*(1-viscosity);
 const pool=s.bound+u.incoming, moved=pool*transfer, mobile=s.mobile+moved;
 const exported=mobile*(0.25+0.5*u.irritation), bulk=exported+mucus*(0.25+0.5*u.irritation);
 const next={bound:pool-moved,mobile:mobile-exported,mucus,initial:s.initial,inflow:s.inflow+u.incoming,outflow:s.outflow+exported};
 if(!Object.values(next).every(Number.isFinite)||!Number.isFinite(bulk))throw Error("overflow");
 return {state:next,retained:next.bound+next.mobile,particle_export:exported,bulk_output:bulk,viscosity_proxy:viscosity,simulation_only:true};
}

function classify(packet,registry){
 const hold=reason=>({trend:"UNKNOWN",cause:"NOT_IDENTIFIABLE",reason,simulation_only:true,authority:false});
 if(!packet||Object.keys(packet).sort().join(",")!=="after,before,tick"||!Number.isInteger(packet.tick)||packet.tick<0)return hold("INVALID_ENVELOPE");
 const seen=new Set();
 function range(xs,epoch){
 if(!Array.isArray(xs)||xs.length!==2)return null;
 let lower=-Infinity,upper=Infinity;const domains=new Set();
 for(const x of xs){
 if(!x||Object.keys(x).sort().join(",")!=="epoch,event,quality,source,tick,unit,value")return null;
 const ref=registry.get(x.source);
 if(!ref||ref.metric!=="retained_mass_proxy"||!Number.isFinite(ref.error)||ref.error<0||typeof ref.domain!=="string"||ref.domain.length===0||ref.active!==true||x.quality!=="VALID"||x.unit!=="abstract_mass"||x.epoch!==epoch||!Number.isFinite(x.value)||x.value<0||!Number.isInteger(x.tick)||x.tick!==packet.tick||typeof x.event!=="string"||!/^EV-[0-9]+$/.test(x.event)||seen.has(x.event)||domains.has(ref.domain))return null;
 seen.add(x.event);domains.add(ref.domain);lower=Math.max(lower,Math.max(0,x.value-ref.error));upper=Math.min(upper,x.value+ref.error);
 }
 return lower<=upper?[lower,upper]:null;
 }
 const a=range(packet.before,"BEFORE"),b=range(packet.after,"AFTER");
 if(!a||!b)return hold("MISSING_CONFLICTING_STALE_OR_UNTRUSTED");
 const delta=[b[0]-a[1],b[1]-a[0]];
 return {trend:delta[1]<0?"DECREASE":delta[0]>0?"INCREASE":"UNRESOLVED",delta,cause:"NOT_IDENTIFIABLE",reason:"CONDITIONAL_ON_DECLARED_CALIBRATION",simulation_only:true,authority:false};
}

function projectBuzz(r){
 if(!r||r.simulation_only!==true||r.authority!==false||r.cause!=="NOT_IDENTIFIABLE"||!["DECREASE","INCREASE","UNRESOLVED","UNKNOWN"].includes(r.trend))return null;
 return {schema:"pulmo.offline-buzz-summary.v1",event_semantic:"RESEARCH_REVIEW_ONLY",trend:r.trend,cause:"NOT_IDENTIFIABLE",simulation_only:true,authority:"READ_ONLY",native_wire_compatible:false};
}
export {evolve,classify,projectBuzz};
