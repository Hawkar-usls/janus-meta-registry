import {readFileSync} from "node:fs";
import {assess,compare,censor,temporal,summarize} from "./admission.mjs";
function exam(data){
 const tests=[];const test=(id,actual,expected)=>tests.push({id,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected)});
 const row={sourceId:"SRC",doi:"10.1098/rsfs.2022.0028",root:"PAPER-JORY",method:"macro",metric:"yield_stress",unit:"Pa",evidenceClass:"PAPER_EXTRACT",claim:"DESCRIPTIVE_ONLY"};
 const trust=new Map([["SRC",{...row,revoked:false}]]);
 test("DESCRIPTIVE_CANDIDATE",assess(row,trust).status,"REVIEW_CANDIDATE");
 for(const [key,value] of [["claim","THERAPY"],["claim","PHYSICAL_CALIBRATION"],["claim","AUTODIDACT_WRITE"],["unit","Pa.s"],["method","micro"],["root","OTHER"],["metric","viscosity"],["evidenceClass","RAW"],["sourceId","UNKNOWN"],["doi","10.0/fake"]])test("REJECT_"+key+"_"+value,assess({...row,[key]:value},trust).status,"HOLD");
 test("IDENTITY_FIELD",assess({...row,patient_id:"synthetic"},trust).status,"HOLD");test("REVOKED",assess(row,new Map([["SRC",{...row,revoked:true}]])).status,"HOLD");test("NO_LEARNING_WRITE",assess(row,trust).learning_write,false);
 const a={metric:"viscosity",unit:"Pa.s",method:"macro",sample:"HBE",window:"same"};test("MATCH",compare(a,{...a}),"COMPARABLE_METADATA_ONLY");for(const [key,value] of [["metric","yield_stress"],["unit","Pa"],["method","micro"],["sample","gastric"],["window","different"]])test("COMPARE_"+key,compare(a,{...a,[key]:value}),"NOT_COMPARABLE");
 test("CENSORED",censor({status:"BELOW_RDL",value:null},0.5),{lower:0,upper:0.5,upper_open:true});test("CENSORED_ZERO_REJECTED",censor({status:"BELOW_RDL",value:0},0.5),null);test("ND_NOT_ZERO",censor({status:"ND",value:null},0.5),null);test("QUANTIFIED_BELOW_LIMIT",censor({status:"QUANTIFIED",value:0.2},0.5),null);test("VALID_QUANTIFIED",censor({status:"QUANTIFIED",value:0.6},0.5),{lower:0.6,upper:0.6,upper_open:false});
 const s=summarize(data);test("PERIPHERAL_POSITIVE",s.peripheral.positive,5);test("CENTRAL_POSITIVE",s.central.positive,2);test("WHOLE_POSITIVE",s.whole.positive,3);test("WHOLE_ZERO",s.whole.zero,1);test("CHEMISTRY_ROWS",data.source_groups[1].rows.length,9);test("CHEMISTRY_VALID_QUANT",data.source_groups[1].rows.every(r=>r.replicates.every(x=>censor(x,r.rdl)!==null)),true);
 test("ACUTE_NOT_DURABLE",temporal({metric:"mean_clearance",sample:"tracer",unit:"percent",window:"90min"},{metric:"retention",sample:"tracer",unit:"fraction",window:"24h",independent:false}),"DURABLE_BENEFIT_NOT_ESTABLISHED");
 test("RAW_NOT_ACQUIRED",data.raw_file_count,0);return tests;
}
const data=JSON.parse(readFileSync(new URL("./EMPIRICAL-EXTRACT.json",import.meta.url),"utf8"));const tests=exam(data);console.log(JSON.stringify({pass:tests.filter(x=>x.pass).length,total:tests.length,tests,summary:summarize(data)},null,2));if(tests.some(x=>!x.pass))process.exitCode=1;
