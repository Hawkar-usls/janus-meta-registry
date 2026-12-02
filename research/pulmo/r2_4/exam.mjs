import {generateKeyPairSync,sign} from "node:crypto";
import assert from "node:assert/strict";
import {makeGate,payload,temporal,learningGate} from "./evidence.mjs";
const rows=[];
function test(id,fn){try{fn();rows.push({id,pass:true})}catch(e){rows.push({id,pass:false,error:String(e)})}}
function fixture(){
 const registry=new Map(),priv=new Map();
 for(const [role,metric] of Object.entries({primary:"delta_plus_bias",reference:"bias_reference",ledger:"delta_ledger"})){
 const {publicKey,privateKey}=generateKeyPairSync("ed25519");registry.set(role,{key:publicKey,metric,root:"ROOT-"+role,active:true});priv.set(role,privateKey);
 }
 function seal(role,value,event,epoch=10){const r=registry.get(role);const body={epoch,event,metric:r.metric,root:r.root,signer:role,value};return {body,signature:sign(null,payload(body),priv.get(role)).toString("hex")}}
 function bundle(y=-3,z=0,l=-3){return {primary:seal("primary",y,"SYN-EV-1"),reference:seal("reference",z,"SYN-EV-2"),ledger:seal("ledger",l,"SYN-EV-3")}}
 return {registry,priv,seal,bundle};
}
test("VALID_SIGNATURES",()=>{const f=fixture();assert.equal(makeGate(f.registry)(f.bundle(),10).trend,"DECREASE")});
test("MUTATED_VALUE",()=>{const f=fixture(),b=f.bundle();b.primary.body.value=3;assert.equal(makeGate(f.registry)(b,10).reason,"SIGNATURE")});
test("BAD_SIGNATURE",()=>{const f=fixture(),b=f.bundle();b.primary.signature="00".repeat(64);assert.equal(makeGate(f.registry)(b,10).reason,"SIGNATURE")});
test("WRONG_KEY",()=>{const f=fixture(),b=f.bundle();b.primary.signature=sign(null,payload(b.primary.body),f.priv.get("ledger")).toString("hex");assert.equal(makeGate(f.registry)(b,10).reason,"SIGNATURE")});
test("REVOKED",()=>{const f=fixture();f.registry.get("ledger").active=false;assert.equal(makeGate(f.registry)(f.bundle(),10).reason,"UNTRUSTED")});
test("SHARED_ROOT",()=>{const f=fixture();f.registry.get("ledger").root=f.registry.get("primary").root;assert.equal(makeGate(f.registry)(f.bundle(),10).reason,"SHARED_DECLARED_ROOT_OR_KEY")});
test("SHARED_KEY",()=>{const f=fixture();f.registry.get("ledger").key=f.registry.get("primary").key;f.priv.set("ledger",f.priv.get("primary"));assert.equal(makeGate(f.registry)(f.bundle(),10).reason,"SHARED_DECLARED_ROOT_OR_KEY")});
test("STALE",()=>{const f=fixture();assert.equal(makeGate(f.registry)(f.bundle(),11).reason,"SCHEMA_OR_STALE")});
test("REPLAY",()=>{const f=fixture(),g=makeGate(f.registry),b=f.bundle();g(b,10);assert.equal(g(b,10).reason,"REPLAY")});
test("DUPLICATE_EVENT",()=>{const f=fixture(),b=f.bundle();b.ledger=f.seal("ledger",-3,"SYN-EV-1");assert.equal(makeGate(f.registry)(b,10).reason,"REPLAY")});
test("MISSING",()=>{const f=fixture(),b=f.bundle();delete b.ledger;assert.equal(makeGate(f.registry)(b,10).status,"HOLD")});
test("UNKNOWN_FIELD",()=>{const f=fixture(),b=f.bundle();b.primary.body.patient_id="SYN-PLACEHOLDER";assert.equal(makeGate(f.registry)(b,10).status,"HOLD")});
test("LEDGER_CONFLICT",()=>{const f=fixture();assert.equal(makeGate(f.registry)(f.bundle(-6,0,6),10).reason,"LEDGER_CONFLICT")});
test("BIAS_CORRECTION",()=>{const f=fixture();assert.equal(makeGate(f.registry)(f.bundle(-3,-6,3),10).trend,"INCREASE")});
test("UNRESOLVED",()=>{const f=fixture();assert.equal(makeGate(f.registry)(f.bundle(0,0,0),10).trend,"UNRESOLVED")});
test("SIGNED_FALSE_CALIBRATION_LIMIT",()=>{const f=fixture(),r=makeGate(f.registry)(f.bundle(-3,0,-3),10);assert.equal(r.trend,"DECREASE");assert.equal(r.cause,"NOT_IDENTIFIABLE");assert.equal(r.learning,false);assert.equal(r.authority,false)});
test("ACUTE_ONLY",()=>assert.equal(temporal({acute:1,longTerm:null,sameMeasurand:true,independentlyValidated:true}),"HOLD"));
test("DIFFERENT_MEASURANDS",()=>assert.equal(temporal({acute:1,longTerm:1,sameMeasurand:false,independentlyValidated:true}),"HOLD"));
test("NO_DURABILITY",()=>assert.equal(temporal({acute:1,longTerm:0,sameMeasurand:true,independentlyValidated:true}),"NO_DURABLE_BENEFIT_ESTABLISHED"));
test("NO_AUTO_LEARNING",()=>assert.equal(learningGate({signatureValid:true,independent:true}).write,false));
console.log(JSON.stringify({pass:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));if(rows.some(x=>!x.pass))process.exitCode=1;
