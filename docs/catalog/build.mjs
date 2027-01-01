import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const topics=["native-model","native-learning","survive","maat","ocean","conductor","nimb","arcus","cortex","aura","chronos","gravity","tachyon","observer","counterforecast","prism","juxtapose","roosters","graf","agape","key","simptomat","beetle","essence","eye","osiris","egypt","wedjat","horus","cousteau","cosmos","scoby","fallout","cinema","lapis","sandman","cstl","indus","demiurge","fundamentum","aifc","connection","antifuck","tranception","linear-a","p-vs-np","trump","hawkar","zerno"];
function tags(path,topics){const s="-"+path.toLowerCase().replace(/[^a-z0-9]+/g,"-")+"-";return topics.filter(t=>s.includes("-"+t+"-")||(t==="native-model"&&s.includes("-nativemodel-"))||(t==="native-learning"&&s.includes("-nativelearning-"))||(t==="chronos"&&s.includes("-chrono-"))||(t==="egypt"&&s.includes("-egy-"))||(t==="counterforecast"&&s.includes("-counter-forecast-"))||(t==="linear-a"&&s.includes("-lineara-")));}
function route(shards,manifest,exportCommit,topics){const seen=new Set(),lookup={},root={};let n=0,tagged=0;const held=new Set(manifest.coverage.held_reflection_excluded_paths??[]),self=manifest.coverage.generated_self_export_prefix;for(const shard of shards){const {index,paths}=shard;for(let i=0;i<paths.length;i++){const p=paths[i];if(seen.has(p)||held.has(p)||p.startsWith(self))throw Error("forbidden or duplicate path");seen.add(p);n++;const tt=tags(p,topics);if(tt.length)tagged++;for(const k of tt){const z=lookup[k]??={matches:0,postings:{}};z.matches++;(z.postings[index]??=[]).push(i);}if(!p.includes("/")){const k=tt[0]??(p.endsWith(".py")?"historical-code":"other");(root[k]??=[]).push([index,i]);}}}
if(n!==manifest.coverage.cataloged_blob_count)throw Error("coverage mismatch");
const sorted=Object.fromEntries(Object.entries(lookup).sort(([a],[b])=>a<b?-1:a>b?1:0));for(const z of Object.values(sorted)){z.shards=Object.keys(z.postings).length;z.fetched_rows=Object.keys(z.postings).reduce((n,i)=>n+manifest.sharding.shards[Number(i)].object_count,0);}
return {schema:"janus.hrain.topic-routing-overlay.v1",authority:"NAVIGATION_ONLY_NO_ADMISSION_NO_MUTATION",export_commit:exportCommit,source_commit:manifest.source_commit,source_catalog:"assets/hrain-full-memory/manifest.json",source_catalog_digest:manifest.catalog_digest,coverage:{cataloged_objects:n,topic_tagged:tagged,untagged:n-tagged,held_reflection_exclusion_count:manifest.coverage.held_reflection_exclusion_count,generated_self_export_exclusion_count:manifest.coverage.generated_self_export_exclusion_count},route_format:"topic -> source shard index -> 0-based row offsets into objects array; untagged records remain in HRAiN",topics:sorted,root_groups:Object.fromEntries(Object.entries(root).sort(([a],[b])=>a<b?-1:a>b?1:0))};}
const repo='Hawkar-usls/janus-meta-registry';
const digest=b=>createHash('sha256').update(b).digest('hex');
async function file(p,ref){
  assert.match(ref,/^[a-f0-9]{40}$/);assert.ok(p.startsWith('assets/hrain-full-memory/'));
  const headers={Accept:'application/vnd.github.raw+json','User-Agent':'JANUS-HRAiN-topic-overlay'};
  if(process.env.GITHUB_TOKEN)headers.Authorization='Bearer '+process.env.GITHUB_TOKEN;
  const r=await fetch('https://api.github.com/repos/'+repo+'/contents/'+p+'?ref='+ref,{headers,signal:AbortSignal.timeout(60000)});
  assert.ok(r.ok,'GitHub read '+r.status+' '+p);return Buffer.from(await r.arrayBuffer());
}
async function manifestAt(ref){
  const m=JSON.parse(await file('assets/hrain-full-memory/manifest.json',ref));
  assert.equal(m.schema,'janus.hrain.full_memory_manifest.v1');assert.equal(m.coverage.coverage_complete,true);
  assert.equal(m.authority.read_only,true);assert.equal(m.authority.claim_promotion_authority_granted,false);
  assert.equal(m.coverage.cataloged_blob_count+m.coverage.held_reflection_exclusion_count+m.coverage.generated_self_export_exclusion_count,m.coverage.tracked_blob_count);
  assert.equal(m.sharding.shard_count,m.sharding.shards.length);
  assert.equal(m.coverage.held_reflection_excluded_paths.length,m.coverage.held_reflection_exclusion_count);return m;
}
async function readShard(m,s,ref){
  assert.equal(s.path,'assets/hrain-full-memory/shards/'+String(s.index).padStart(4,'0')+'.json');
  const b=await file(s.path,ref);assert.equal(digest(b),s.sha256,'HRAiN shard digest mismatch '+s.path);
  const x=JSON.parse(b);assert.equal(x.shard_index,s.index);assert.equal(x.source_commit,m.source_commit);
  assert.equal(x.objects.length,s.object_count);assert.equal(x.objects[0].path,s.first_path);assert.equal(x.objects.at(-1).path,s.last_path);
  const held=new Set(m.coverage.held_reflection_excluded_paths);
  for(const o of x.objects){assert.ok(!held.has(o.path)&&!o.path.startsWith(m.coverage.generated_self_export_prefix),'excluded object');assert.equal(o.read_only,true);assert.equal(o.scientific_authority_granted,false);}
  return x.objects;
}
async function main(){
  const [mode,dir,refOrTopic]=process.argv.slice(2);assert.ok(['verify','build','lookup'].includes(mode)&&dir);
  const target=path.join(dir,'topic-route.jsonl'),stored=mode==='build'?null:JSON.parse(fs.readFileSync(target,'utf8'));
  const ref=stored?.export_commit??refOrTopic,m=await manifestAt(ref);
  if(mode==='lookup'){
    assert.equal(stored.source_catalog_digest,m.catalog_digest);const topic=refOrTopic,r=stored.topics[topic];assert.ok(r,'unknown exact topic');
    const out=[];for(const [idx,positions] of Object.entries(r.postings)){const objs=await readShard(m,m.sharding.shards[Number(idx)],ref);
      for(const position of positions){const o=objs[position];assert.ok(o&&tags(o.path,topics).includes(topic),'invalid topic posting');out.push(o);}}
    assert.equal(out.length,r.matches);console.log(JSON.stringify(out,null,2));return;
  }
  const shards=[];for(let i=0;i<m.sharding.shards.length;i+=6){shards.push(...await Promise.all(m.sharding.shards.slice(i,i+6).map(async s=>({index:s.index,paths:(await readShard(m,s,ref)).map(o=>o.path)}))));}
  const fresh=route(shards,m,ref,topics),body=JSON.stringify(fresh)+'\n';
  if(mode==='verify'){
    assert.equal(fs.readFileSync(target,'utf8'),body,'routing mismatch');assert.ok(!fs.existsSync(path.join(dir,'shards')),'duplicate catalog payload');
    const bad=structuredClone(stored);bad.topics[Object.keys(bad.topics)[0]].matches++;assert.notEqual(JSON.stringify(bad)+'\n',body);
    const missing=structuredClone(shards);missing[0].paths.pop();assert.throws(()=>route(missing,m,ref,topics));
    const held=structuredClone(shards);held[0].paths[0]=m.coverage.held_reflection_excluded_paths[0];assert.throws(()=>route(held,m,ref,topics));
  }else{fs.mkdirSync(dir,{recursive:true});fs.writeFileSync(target,body);}
  console.log(JSON.stringify({schema:'janus.hrain.topic_router_integrity.v1',status:'PASS_ROUTING_ONLY',source_commit:m.source_commit,export_commit:ref,cataloged_objects:fresh.coverage.cataloged_objects,held_paths_excluded:fresh.coverage.held_reflection_exclusion_count,shards_verified:m.sharding.shard_count,topics:Object.keys(fresh.topics).length,negative_tests:mode==='verify'?3:0,route_sha256:digest(body),lookup:Object.fromEntries(['nimb','ocean','conductor','chronos','native-model','survive','maat'].map(k=>[k,fresh.topics[k]?{matches:fresh.topics[k].matches,shards:fresh.topics[k].shards,fetched_rows:fresh.topics[k].fetched_rows}:null]))},null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1});
