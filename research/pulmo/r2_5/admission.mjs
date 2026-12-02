function assess(record,trust){
 const hold=reason=>({status:"HOLD",reason,learning_write:false,clinical_authority:false});
 if(!record||typeof record!=="object"||!trust||!(trust instanceof Map))return hold("INVALID");
 const keys="claim,doi,evidenceClass,method,metric,root,sourceId,unit";
 if(Object.keys(record).sort().join(",")!==keys)return hold("SCHEMA");
 const r=trust.get(record.sourceId);
 if(!r||r.revoked||r.doi!==record.doi||r.root!==record.root||r.method!==record.method||r.metric!==record.metric||r.unit!==record.unit||r.evidenceClass!==record.evidenceClass)return hold("SOURCE_OR_MEASURAND_MISMATCH");
 if(record.claim!=="DESCRIPTIVE_ONLY")return hold("CLAIM_EXCEEDS_EVIDENCE");
 return {status:"REVIEW_CANDIDATE",reason:"PINNED_METADATA_ONLY__NO_PHYSICAL_CERTIFICATION",learning_write:false,clinical_authority:false};
}

function compare(a,b){
 if(!a||!b||a.metric!==b.metric||a.unit!==b.unit||a.method!==b.method||a.sample!==b.sample||a.window!==b.window)return "NOT_COMPARABLE";
 return "COMPARABLE_METADATA_ONLY";
}

function censor(x,rdl){if(!x||!Number.isFinite(rdl)||rdl<=0)return null;if(x.status==="BELOW_RDL"&&x.value===null)return {lower:0,upper:rdl,upper_open:true};if(x.status==="QUANTIFIED"&&Number.isFinite(x.value)&&x.value>=rdl)return {lower:x.value,upper:x.value,upper_open:false};return null}

function temporal(acute,durable){if(!acute||!durable||acute.metric!==durable.metric||acute.sample!==durable.sample||acute.unit!==durable.unit||acute.window===durable.window||durable.independent!==true)return "DURABLE_BENEFIT_NOT_ESTABLISHED";return "REVIEW_REQUIRED_NO_CAUSAL_CLAIM"}

function summarize(data){const b=data.source_groups.find(x=>x.id==="BENNETT-2024");const result={};for(const [k,v] of Object.entries(b.regional)){const deltas=v.baseline.map((a,i)=>Math.round((v.challenge[i]-a)*10)/10);result[k]={deltas,positive:deltas.filter(x=>x>0).length,negative:deltas.filter(x=>x<0).length,zero:deltas.filter(x=>x===0).length,mean:Math.round(deltas.reduce((a,b)=>a+b,0)/deltas.length*100)/100}}return result}
export {assess,compare,censor,temporal,summarize};
