import { verify, createHash } from "node:crypto";
const FIELDS="epoch,event,metric,root,signer,value";
const roles={primary:"delta_plus_bias",reference:"bias_reference",ledger:"delta_ledger"};
const sha=x=>createHash("sha256").update(x).digest("hex");
const canonical=x=>JSON.stringify(Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])));
export function payload(x){return Buffer.from("PULMO-R2.4-SYNTHETIC\n"+canonical(x),"utf8")}
export function makeGate(registry){
 const seen=new Set();
 return function assess(bundle,epoch){
 const reject=reason=>({status:"HOLD",trend:"UNKNOWN",cause:"NOT_IDENTIFIABLE",reason,learning:false,authority:false});
 if(!bundle||Object.keys(bundle).sort().join(",")!=="ledger,primary,reference"||!Number.isSafeInteger(epoch)||epoch<0)return reject("SCHEMA");
 const roots=new Set(),keys=new Set(),events=new Set(),v={};
 for(const [role,metric] of Object.entries(roles)){
 const item=bundle[role];if(!item||Object.keys(item).sort().join(",")!=="body,signature")return reject("SCHEMA");
 const b=item.body;if(!b||Object.keys(b).sort().join(",")!==FIELDS||b.metric!==metric||b.epoch!==epoch||!Number.isSafeInteger(b.value)||Math.abs(b.value)>1000000||typeof b.event!=="string"||!/^SYN-EV-[0-9]+$/.test(b.event)||typeof item.signature!=="string"||!/^[0-9a-f]{128}$/.test(item.signature))return reject("SCHEMA_OR_STALE");
 const r=registry.get(b.signer);if(!r||r.active!==true||r.metric!==metric||r.root!==b.root)return reject("UNTRUSTED");
 const fp=sha(r.key.export({type:"spki",format:"der"}));
 if(roots.has(r.root)||keys.has(fp))return reject("SHARED_DECLARED_ROOT_OR_KEY");
 if(events.has(b.event)||seen.has(b.event))return reject("REPLAY");
 if(!verify(null,payload(b),r.key,Buffer.from(item.signature,"hex")))return reject("SIGNATURE");
 roots.add(r.root);keys.add(fp);events.add(b.event);v[role]=b.value;
 }
 for(const id of events)seen.add(id);
 const delta=v.primary-v.reference;
 if(Math.abs(delta-v.ledger)>3)return reject("LEDGER_CONFLICT");
 const lo=Math.max(delta-2,v.ledger-1),hi=Math.min(delta+2,v.ledger+1);
 return {status:"AUTHENTIC_SYNTHETIC",trend:hi<0?"DECREASE":lo>0?"INCREASE":"UNRESOLVED",interval:[lo,hi],cause:"NOT_IDENTIFIABLE",reason:"CONDITIONAL_ON_TRUE_CALIBRATION",learning:false,authority:false};
 };
}
export function temporal({acute,longTerm,sameMeasurand,independentlyValidated}){
 if(!Number.isFinite(acute)||!Number.isFinite(longTerm)||sameMeasurand!==true||independentlyValidated!==true)return "HOLD";
 return acute>0&&longTerm>0?"CONDITIONAL_CONCORDANCE":"NO_DURABLE_BENEFIT_ESTABLISHED";
}
export function learningGate(record){
 // This research branch has no AUTODIDACT write authority.
 return {status:"QUARANTINE_CANDIDATE",write:false,reason:"INDEPENDENT_REVIEW_AND_SEPARATE_AUTHORIZATION_REQUIRED"};
}
