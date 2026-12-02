function analyze(data){
 const mask=data["WLMask.txt"].map(r=>r.map(v=>Number(v!==0)));const h=mask.length,w=mask[0].length;
 const sum=a=>a.flat().reduce((s,x)=>s+x,0);
 const corrected=(a,m,b,scale=1,shift=0)=>mask.map((row,i)=>row.map((v,j)=>v*((a[i][j+shift]??0)/2-(m[i][j+shift]??0)*2.01/2-b[i][j]*scale/4)));
 function areaGrid(a){
 const out=Array.from({length:16},()=>Array(8).fill(0));
 for(let i=0;i<h;i++)for(let j=0;j<w;j++)for(let y=Math.floor(i*16/h);y<Math.min(16,Math.ceil((i+1)*16/h));y++)for(let x=Math.floor(j*8/w);x<Math.min(8,Math.ceil((j+1)*8/w));x++){
 const fy=Math.max(0,Math.min(i+1,(y+1)*h/16)-Math.max(i,y*h/16)),fx=Math.max(0,Math.min(j+1,(x+1)*w/8)-Math.max(j,x*w/8));out[y][x]+=a[i][j]*fy*fx}
 return out;
 }
 // Separate bin-first implementation of boundary weighting in author pixel2grid.
 function referenceGrid(a){return Array.from({length:16},(_,y)=>Array.from({length:8},(_,x)=>{
 const ly=y*h/16,hy=(y+1)*h/16,lx=x*w/8,hx=(x+1)*w/8;const y0=Math.floor(ly),y1=Math.floor(hy),x0=Math.floor(lx),x1=Math.floor(hx);let s=0;
 for(let i=y0;i<=Math.min(y1,h-1);i++)for(let j=x0;j<=Math.min(x1,w-1);j++){
 const wy=(i===y0?y0-ly+1:1)*(i===y1?hy-y1:1),wx=(j===x0?x0-lx+1:1)*(j===x1?hx-x1:1);s+=a[i][j]*wx*wy}
 return s}))}
 const diff=(a,b)=>a.flat().map((v,i)=>Math.abs(v-b.flat()[i]));
 const rows=[];
 for(const t of [0,1,39])for(const view of ["anterior","posterior"]){
 const [a,m,b]=view==="anterior"?[data["AntScans/Tc_"+(1+t)+".txt"],data["AntScans/Tc_"+(81+t)+".txt"],data["AntBgScans/Bg_1.txt"]]:[data["TcScans/Tc_"+(41+t)+".txt"],data["TcScans/Tc_"+(121+t)+".txt"],data["BgScans/Bg_2.txt"]];
 if([a,m,b].some(z=>z.length!==h||z.some(r=>r.length!==w||r.some(v=>!Number.isFinite(v)))))throw Error("shape");
 const z=corrected(a,m,b),g=areaGrid(z),r=referenceGrid(z),d=diff(g,r),den=g.flat().reduce((s,x)=>s+Math.abs(x),0);
 const rel=alt=>diff(g,alt).reduce((s,x)=>s+x,0)/den;
 rows.push({minute:2*t,view,grid_cells:128,max_abs_difference:Math.max(...d),sum_abs_difference:d.reduce((s,x)=>s+x,0),conservation_residual:Math.abs(sum(g)-sum(z)),background_scale_0_9_relative_L1:rel(areaGrid(corrected(a,m,b,.9))),background_scale_1_1_relative_L1:rel(areaGrid(corrected(a,m,b,1.1))),shift_plus_one_pixel_relative_L1:rel(areaGrid(corrected(a,m,b,1,1))),negative_grid_cells:g.flat().filter(x=>x<0).length});
 }
 return rows;
}
export {analyze};
