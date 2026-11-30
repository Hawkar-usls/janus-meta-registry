function registration(a){
 const h=a.length,w=a[0].length;
 function score(b,dy,dx){
 let x=0,y=0,xx=0,yy=0,xy=0,n=0;
 for(let i=4;i<h-4;i++)for(let j=4;j<w-4;j++){const p=a[i][j],q=b[i+dy][j+dx];x+=p;y+=q;xx+=p*p;yy+=q*q;xy+=p*q;n++}
 const den=Math.sqrt((xx-x*x/n)*(yy-y*y/n));return den>0?(xy-x*y/n)/den:-Infinity;
 }
 const results=[];
 for(const [dy,dx] of [[0,0],[1,0],[-1,0],[0,1],[0,-1],[2,-2],[-2,2]]){
 const b=a.map((row,i)=>row.map((v,j)=>1.1*(a[i-dy]?.[j-dx]??0)+2));
 const candidates=[];for(let y=-2;y<=2;y++)for(let x=-2;x<=2;x++)candidates.push({dy:y,dx:x,score:score(b,y,x)});
 candidates.sort((p,q)=>q.score-p.score);
 const best=candidates[0],margin=best.score-candidates[1].score;
 results.push({expected:[dy,dx],estimated:[best.dy,best.dx],margin,pass:best.dy===dy&&best.dx===dx&&margin>1e-8})
 }
 return results;
}
export {registration};
