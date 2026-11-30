function infer(packet,registry){
 const unknown=reason=>({trend:"UNKNOWN",cause:"NOT_IDENTIFIABLE",reason,authority:false,simulation_only:true,calibration:"CONDITIONAL_NOT_VERIFIED"});
 const exact=(x,fields)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===fields;
 const isInt=x=>Number.isSafeInteger(x)&&Math.abs(x)<=1000000;
 if(!exact(packet,"ledger,primary,reference,tick")||!isInt(packet.tick)||packet.tick<0||!(registry instanceof Map))return unknown("INVALID_ENVELOPE");
 const seenEvents=new Set(),seenRoots=new Set(),intervals={};
 for(const [key,metric] of [["primary","delta_plus_bias"],["reference","bias_reference"],["ledger","delta_ledger"]]){
   const x=packet[key];
   if(!exact(x,"event,metric,quality,source,tick,unit,value")||!/^SYN-EV-[0-9]{1,9}$/.test(x.event)||seenEvents.has(x.event)||x.metric!==metric||x.unit!=="abstract_delta"||x.quality!=="VALID"||x.tick!==packet.tick||!isInt(x.value))return unknown("MISSING_STALE_REPLAY_OR_SCHEMA");
   seenEvents.add(x.event);
   const r=registry.get(x.source);
   if(!r||r.metric!==metric||r.active!==true||r.fixture_only!==true||!isInt(r.error)||r.error<0||!Array.isArray(r.roots)||r.roots.length===0||r.roots.some(q=>typeof q!=="string"||!/^ROOT-[A-Z0-9-]{1,40}$/.test(q))||new Set(r.roots).size!==r.roots.length)return unknown("UNTRUSTED_FIXTURE");
   if(r.roots.some(q=>seenRoots.has(q)))return unknown("SHARED_DECLARED_PROVENANCE");
   for(const q of r.roots)seenRoots.add(q);
   intervals[key]=[x.value-r.error,x.value+r.error];
 }
 const [yl,yh]=intervals.primary,[zl,zh]=intervals.reference,[ll,lh]=intervals.ledger;
 const corrected=[yl-zh,yh-zl],lo=Math.max(corrected[0],ll),hi=Math.min(corrected[1],lh);
 if(lo>hi)return unknown("CONFLICTING_INDEPENDENT_WITNESS");
 return {trend:hi<0?"DECREASE":lo>0?"INCREASE":"UNRESOLVED",delta:[lo,hi],bias:intervals.reference,cause:"NOT_IDENTIFIABLE",reason:"CONDITIONAL_ON_MODEL_AND_TRUE_CALIBRATION",authority:false,simulation_only:true,calibration:"CONDITIONAL_NOT_VERIFIED"};
}
export {infer};
