// Metadata-only catalog. Does not open or execute any archived blob.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const topics=["native-model","native-learning","survive","maat","ocean","conductor","nimb","arcus","cortex","aura","chronos","gravity","tachyon","observer","counterforecast","prism","juxtapose","roosters","graf","agape","key","simptomat","beetle","essence","eye","osiris","egypt","wedjat","horus","cousteau","cosmos","scoby","fallout","cinema","lapis","sandman","cstl","indus","demiurge","fundamentum","aifc","connection","antifuck","tranception","linear-a","p-vs-np","trump","hawkar","zerno"];
function tags(path,topics){const p=path.toLowerCase().replace(/[^a-z0-9]+/g,"-");const s="-"+p+"-";return topics.filter(t=>s.includes("-"+t+"-")||(t==="native-model"&&s.includes("-nativemodel-"))||(t==="native-learning"&&s.includes("-nativelearning-"))||(t==="chronos"&&s.includes("-chrono-"))||(t==="egypt"&&s.includes("-egy-"))||(t==="counterforecast"&&s.includes("-counter-forecast-"))||(t==="linear-a"&&s.includes("-lineara-")));}
function build(entries,source,topics){
 const cmp=(a,b)=>a<b?-1:a>b?1:0, files={}, groups={}, dirs={}, routes={}, seen=new Set();
 for(const e of entries){if(e.path.startsWith("docs/catalog/"))continue;if(seen.has(e.path)||!e.path||!["blob","commit"].includes(e.type)||!(/^[a-f0-9]{40}$/.test(e.sha)))throw Error("bad tree entry "+e.path);seen.add(e.path);
 const top=e.path.includes("/")?e.path.split("/")[0]:"@root"; dirs[top]=(dirs[top]||0)+1;
 const tt=tags(e.path,topics), key=tt.length?"topic-"+tt[0]:"location-"+(top==="@root"?"root":top.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,""));
 (groups[key]??=[]).push([e.path,e.sha,e.size??null,e.mode,e.type,tt]);}
 const shards={};for(const key of Object.keys(groups).sort(cmp)){let rows=groups[key].sort((a,b)=>cmp(a[0],b[0]));for(let i=0;i<rows.length;i+=300){let r=rows.slice(i,i+300),name=key+"-"+String(i/300+1).padStart(3,"0")+".json";files["shards/"+name]=JSON.stringify(r)+"\n";shards[name]={count:r.length};for(const row of r)for(const t of row[5]){const z=routes[t]??={matches:0,shards:[]};z.matches++;if(z.shards.at(-1)!==name)z.shards.push(name);}}}
 const manifest={schema:"janus.meta-registry.path-catalog.v1",source_commit:source,scope:"tracked Git entries excluding docs/catalog/ generated navigation",status:"NAVIGATION_ONLY_NOT_EVIDENCE_OR_ADMISSION",topic_basis:"literal normalized path tokens; untagged paths remain in location shards; no semantic or evidence-status inference",columns:["path","git_object_id","git_size_bytes","git_mode","git_type","path_topic_tags"],file_count:seen.size,locations:Object.fromEntries(Object.entries(dirs).sort((a,b)=>cmp(a[0],b[0]))),shards,topics:Object.fromEntries(Object.entries(routes).sort((a,b)=>cmp(a[0],b[0])))};
 const bench={baseline_records:seen.size,method:"number of metadata rows examined for complete path-token topic lookup; excludes index open/network/time",queries:{}};
 for(const t of ["ocean","nimb","chronos","native-model","conductor","survive","maat","graf","agape","osiris"]){const z=routes[t];if(z)bench.queries[t]={matches:z.matches,shards:z.shards.length,routed_records:z.shards.reduce((n,s)=>n+shards[s].count,0)};}
 manifest.lookup_comparison=bench;files["manifest.json"]=JSON.stringify(manifest,null,2)+"\n";
 return {files,manifest};
}
const repo='Hawkar-usls/janus-meta-registry';
async function api(p) {
  const token=process.env.GITHUB_TOKEN;
  const headers={Accept:'application/vnd.github+json','User-Agent':'JANUS-Registry-Catalog'};
  if(token)headers.Authorization='Bearer '+token;
  const r=await fetch('https://api.github.com/repos/'+repo+p,{headers,signal:AbortSignal.timeout(60000)});
  if(!r.ok)throw Error('GitHub API '+r.status+' '+p);
  return r.json();
}
async function tree(sha){
  assert.match(sha,/^[a-f0-9]{40}$/);
  const full=await api('/git/trees/'+sha+'?recursive=1');
  if(!full.truncated)return full.tree.filter(x=>x.type!=='tree');
  const entries=[];
  async function walk(id,prefix){
    const obj=await api('/git/trees/'+id);
    assert.equal(obj.truncated,false,'nonrecursive tree truncated');
    for(const e of obj.tree){const p=prefix+e.path;if(e.type==='tree')await walk(e.sha,p+'/');else entries.push({...e,path:p});}
  }
  await walk(sha,'');
  return entries;
}
function verify(manifest, read, sourceEntries){
  const expected=new Map(sourceEntries.filter(e=>!e.path.startsWith('docs/catalog/')).map(e=>[e.path,e]));
  assert.equal(manifest.file_count,expected.size);
  const seen=new Set(), reconstructed=new Map();
  for(const [name,meta] of Object.entries(manifest.shards)){
    assert.match(name,/^[a-z0-9-]+\.json$/);
    const rows=JSON.parse(read('shards/'+name));
    assert.equal(rows.length,meta.count);assert.ok(rows.length<=300);
    for(const row of rows){
      const [p,oid,size,mode,type,tt]=row, e=expected.get(p);
      assert.ok(e,'unknown path '+p);assert.ok(!seen.has(p),'duplicate path '+p);seen.add(p);
      assert.deepEqual([oid,size,mode,type],[e.sha,e.size??null,e.mode,e.type]);
      assert.deepEqual(tt,tags(p,topics));
      for(const tag of tt){const z=reconstructed.get(tag)??{matches:0,shards:new Set()};z.matches++;z.shards.add(name);reconstructed.set(tag,z);}
    }
  }
  assert.equal(seen.size,expected.size);
  assert.equal(reconstructed.size,Object.keys(manifest.topics).length);
  for(const [tag,z] of reconstructed){assert.equal(manifest.topics[tag].matches,z.matches);assert.deepEqual([...z.shards].sort(),[...manifest.topics[tag].shards].sort());}
}
async function main(){
  const [mode,dir,ref]=process.argv.slice(2);
  assert.ok(['verify','build'].includes(mode)&&dir,'usage: node build.mjs verify|build DIRECTORY [COMMIT]');
  const read=p=>fs.readFileSync(path.join(dir,p),'utf8');
  const actual=mode==='verify'?JSON.parse(read('manifest.json')):null;
  const sha=actual?.source_commit??ref;
  const entries=await tree(sha);
  const generated=build(entries,sha,topics);
  if(mode==='verify'){
    verify(actual,read,entries);
    assert.deepEqual(fs.readdirSync(path.join(dir,'shards')).sort(),Object.keys(generated.manifest.shards).sort());
    for(const [p,body] of Object.entries(generated.files))assert.equal(read(p),body,'determinism mismatch '+p);
    const name=Object.keys(actual.shards)[0], filename='shards/'+name, rows=JSON.parse(read(filename));
    assert.throws(()=>verify(actual,p=>p===filename?JSON.stringify(rows.slice(1)):read(p),entries));
    assert.throws(()=>verify(actual,p=>p===filename?JSON.stringify([['missing',...rows[0].slice(1)],...rows.slice(1)]):read(p),entries));
    const bad=structuredClone(actual);const tag=Object.keys(bad.topics)[0];bad.topics[tag].matches++;
    assert.throws(()=>verify(bad,read,entries));
  }else{
    fs.mkdirSync(path.join(dir,'shards'),{recursive:true});
    assert.equal(fs.readdirSync(path.join(dir,'shards')).length,0,'build output must be empty');
    for(const [p,body] of Object.entries(generated.files))fs.writeFileSync(path.join(dir,p),body);
    verify(generated.manifest,read,entries);
  }
  const hashes=Object.fromEntries(Object.keys(generated.files).sort().map(p=>[p,createHash('sha256').update(read(p)).digest('hex')]));
  console.log(JSON.stringify({schema:'janus.catalog.integrity_receipt.v1',status:'PASS_CATALOG_ONLY',source_commit:sha,files:generated.manifest.file_count,shards:Object.keys(generated.manifest.shards).length,negative_tests:mode==='verify'?3:0,scope:'metadata not learning admission',sha256:hashes,lookup:generated.manifest.lookup_comparison},null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1});
