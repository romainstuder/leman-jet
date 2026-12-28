// Bake the true-scale terrain into delta-encoded, gzipped Uint16 height grids.
const fs=require('fs'),zlib=require('zlib'),G=require('./geo_core.js');
const geo=JSON.parse(fs.readFileSync(process.argv[2]));
const OUT=process.argv[3];
const S20=20,ring=[];for(let i=0;i<geo.lake.length;i+=2)ring.push([geo.lake[i]*S20,geo.lake[i+1]*S20]);
// north (Swiss) chain = the half from Geneva to the eastern end with the smaller mean z
const iE=ring.reduce((b,p,i)=>p[0]>ring[b][0]?i:b,0);let za=0,zb=0;ring.forEach((p,i)=>{if(i<iE)za+=p[1]/iE;else zb+=p[1]/(ring.length-iE)});
const isN=ring.map((_,i)=>(i<iE)===(za<zb));
function edt1(f,n,d,v,zz){let k=0;v[0]=0;zz[0]=-1e20;zz[1]=1e20;for(let q=1;q<n;q++){let s=((f[q]+q*q)-(f[v[k]]+v[k]*v[k]))/(2*q-2*v[k]);while(s<=zz[k]){k--;s=((f[q]+q*q)-(f[v[k]]+v[k]*v[k]))/(2*q-2*v[k])}k++;v[k]=q;zz[k]=s;zz[k+1]=1e20}
  k=0;for(let q=0;q<n;q++){while(zz[k+1]<q)k++;d[q]=(q-v[k])**2+f[v[k]]}}
function edt(seed,W,H){const INF=1e12,g=new Float64Array(W*H);for(let i=0;i<W*H;i++)g[i]=seed[i]?0:INF;const N=Math.max(W,H),f=new Float64Array(N),d=new Float64Array(N),v=new Int32Array(N),zz=new Float64Array(N+1);
  for(let x=0;x<W;x++){for(let y=0;y<H;y++)f[y]=g[y*W+x];edt1(f,H,d,v,zz);for(let y=0;y<H;y++)g[y*W+x]=d[y]}
  for(let y=0;y<H;y++){for(let x=0;x<W;x++)f[x]=g[y*W+x];edt1(f,W,d,v,zz);for(let x=0;x<W;x++)g[y*W+x]=Math.sqrt(d[x])}return g}
// motorway tunnels: the real hills they pass under are missing from the synthetic terrain, so raise a ridge over each one
const TUN=[];for(const r of geo.roads){if(!r.b)continue;const p=r.p.map(v=>v*S20);for(let i=0;i<r.b.length;){if(r.b[i]!==2){i++;continue}let j=i;while(j<r.b.length&&r.b[j]===2)j++;
  const pts=[];for(let k=Math.max(0,i-1);k<=Math.min(r.b.length-1,j);k++)pts.push([p[2*k],p[2*k+1]]);TUN.push(pts);i=j}}
function tunnelHills(HF,x0,z0,W,H,st,DW,INS){
  const at=(x,z)=>{const i=Math.max(0,Math.min(W-1,Math.round((x-x0)/st))),j=Math.max(0,Math.min(H-1,Math.round((z-z0)/st)));return HF[j*W+i]};
  for(const pts of TUN){let L=0;const S=[0];for(let k=1;k<pts.length;k++){L+=Math.hypot(pts[k][0]-pts[k-1][0],pts[k][1]-pts[k-1][1]);S.push(L)}
    if(pts[0][0]<x0-400||pts[0][0]>x0+W*st+400||pts[0][1]<z0-400||pts[0][1]>z0+H*st+400)continue;
    const ha=at(...pts[0]),hb=at(...pts[pts.length-1]),R=260;
    let bx0=1e9,bx1=-1e9,bz0=1e9,bz1=-1e9;for(const[x,z]of pts){bx0=Math.min(bx0,x);bx1=Math.max(bx1,x);bz0=Math.min(bz0,z);bz1=Math.max(bz1,z)}
    const i0=Math.max(0,Math.floor((bx0-R-x0)/st)),i1=Math.min(W-1,Math.ceil((bx1+R-x0)/st)),j0=Math.max(0,Math.floor((bz0-R-z0)/st)),j1=Math.min(H-1,Math.ceil((bz1+R-z0)/st));
    for(let j=j0;j<=j1;j++)for(let i=i0;i<=i1;i++){const x=x0+i*st,z=z0+j*st;let bd=1e18,bs=0;
      for(let k=0;k<pts.length-1;k++){const[ax,az]=pts[k],[cx,cz]=pts[k+1],ex=cx-ax,ez=cz-az,l2=ex*ex+ez*ez||1;let t=((x-ax)*ex+(z-az)*ez)/l2;t=t<0?0:t>1?1:t;const dd=(x-ax-ex*t)**2+(z-az-ez*t)**2;if(dd<bd){bd=dd;bs=S[k]+t*Math.sqrt(l2)}}
      const dist=Math.sqrt(bd),u=bs/(L||1),road=ha+(hb-ha)*u,cover=24*Math.min(1,Math.min(bs,L-bs)/70)-2;
      const top=road+cover+10*Math.sin(Math.PI*u)-Math.max(0,dist-22)*.42;if(top>HF[j*W+i]&&!(DW&&DW[j*W+i]>.01)&&!(INS&&INS[j*W+i]))HF[j*W+i]=top}}}
// real terrain (swissALTI3D grids written by tools/swisstopo/fetch_swisstopo.py) replaces the modelled heights on land
const path=require('path'),DEMDIR=path.join(path.dirname(process.argv[2]),'data'),DEMS=[];
if(fs.existsSync(DEMDIR))for(const f of fs.readdirSync(DEMDIR))if(/^dem_.*\.json$/.test(f)){const m=JSON.parse(fs.readFileSync(path.join(DEMDIR,f)));const b=fs.readFileSync(path.join(DEMDIR,m.file));m.h=new Float32Array(b.buffer,b.byteOffset,m.W*m.H);DEMS.push(m);console.log('real terrain',m.name,m.W+'x'+m.H,'@',m.st,'m')}
DEMS.sort((a,b)=>b.st-a.st);   // coarse first: each finer area is laid over what is already there
// Every real grid covering a point counts: near its edge a grid fades into the one beneath or beside it, and only where no
// other covers the point into the made-up hills. (It used to fade straight to those, leaving walls where two areas met.)
function demAt(x,z){let v=0,W=0;for(const m of DEMS){const fx=(x-m.x0)/m.st,fz=(z-m.z0)/m.st;if(fx<0||fz<0||fx>=m.W-1||fz>=m.H-1)continue;const i=Math.floor(fx),j=Math.floor(fz),u=fx-i,q=fz-j,H_=m.h,W_=m.W;
  const a=H_[j*W_+i],b=H_[j*W_+i+1],c=H_[(j+1)*W_+i],d=H_[(j+1)*W_+i+1];if(!(a===a&&b===b&&c===c&&d===d))continue;
  const e=Math.min(fx,fz,m.W-1-fx,m.H-1-fz)*m.st,w=G.sm(0,m.st>10?700:300,e),h=a*(1-u)*(1-q)+b*u*(1-q)+c*(1-u)*q+d*u*q;if(w<=0)continue;
  const k=w/(w+W*(1-w));v=v*(1-k)+h*k;W=1-(1-W)*(1-w)}return W>0?[v,W]:null}
function bake(name,x0,z0,W,H,st){
  const t0=Date.now(),inside=new Uint8Array(W*H),sN=new Uint8Array(W*H),sS=new Uint8Array(W*H);
  // lake interior by scanline
  for(let j=0;j<H;j++){const z=z0+j*st,xs=[];for(let i=0,k=ring.length-1;i<ring.length;k=i++){const[a,b]=[ring[k],ring[i]];if((a[1]>z)!==(b[1]>z))xs.push(a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1]))}
    xs.sort((a,b)=>a-b);for(let k=0;k+1<xs.length;k+=2){const i0=Math.max(0,Math.ceil((xs[k]-x0)/st)),i1=Math.min(W-1,Math.floor((xs[k+1]-x0)/st));for(let i=i0;i<=i1;i++)inside[j*W+i]=1}}
  // shoreline seeds, densely sampled
  for(let i=0;i<ring.length;i++){const a=ring[i],b=ring[(i+1)%ring.length],L=Math.hypot(b[0]-a[0],b[1]-a[1]),n=Math.ceil(L/(st*.4));const tgt=isN[i]?sN:sS;
    for(let k=0;k<=n;k++){const x=a[0]+(b[0]-a[0])*k/n,z=a[1]+(b[1]-a[1])*k/n,ii=Math.round((x-x0)/st),jj=Math.round((z-z0)/st);if(ii>=0&&ii<W&&jj>=0&&jj<H)tgt[jj*W+ii]=1}}
  const DN=edt(sN,W,H),DS=edt(sS,W,H);
  // grids that don't contain the lake get an empty seed set; fall back to analytic distances there
  const hasN=sN.some(v=>v),hasS=sS.some(v=>v);
  const out=new Uint16Array(W*H),HF=new Float32Array(W*H);let mn=1e9,mx=-1e9;
  for(let j=0;j<H;j++)for(let i=0;i<W;i++){const k=j*W+i,x=x0+i*st,z=z0+j*st;
    let dN=hasN?DN[k]*st:1e7,dS=hasS?DS[k]*st:1e7;
    if(!hasN||!hasS){/* analytic: distance to the nearest ring point */let bN=1e18,bS=1e18;for(let q=0;q<ring.length;q+=2){const dd=(ring[q][0]-x)**2+(ring[q][1]-z)**2;if(isN[q]){if(dd<bN)bN=dd}else if(dd<bS)bS=dd}dN=Math.sqrt(bN);dS=Math.sqrt(bS)}
    const d=Math.min(dN,dS)*(inside[k]?-1:1);HF[k]=G.heightFrom(x,z,d,dN,dS)}
  // cells inside the lake outline never stand above the water (shoreline seeds have distance 0 and would get land heights)
  for(let k=0;k<W*H;k++)if(inside[k]&&HF[k]>-.3)HF[k]=-.3;
  const DW=new Float32Array(W*H);
  let WET=0;if(DEMS.length)for(let j=0;j<H;j++)for(let i=0;i<W;i++){const k=j*W+i;if(inside[k])continue;const r=demAt(x0+i*st,z0+j*st);if(!r)continue;DW[k]=r[1];const near=Math.min(hasN?DN[k]*st:1e7,hasS?DS[k]*st:1e7)<700,wet=near&&r[0]<.6;if(!near&&r[0]<.6)r[0]=.6;   // land lower than the lake far from its shore (below Geneva, the Jura's west foot) stays dry
    if(wet)WET++;HF[k]=wet&&r[1]>.5?Math.min(-.3,r[0]-.3):HF[k]*(1-r[1])+Math.max(.4,r[0])*r[1]}
  // the surveyed Rhône (lake to Brig) keeps a bed under its water level, whatever the grid
  {const R=G.RHONE;for(let q=0;q+1<R.n;q++){if(R.H[q]>30||R.H[q+1]>30)continue;const ax=R.X[q],az=R.Z[q],ex=R.X[q+1]-ax,ez=R.Z[q+1]-az,l2=ex*ex+ez*ez||1,rad=st>25?74:34,dy=st>25?.4:2;
    for(let j=Math.max(0,Math.floor((Math.min(az,az+ez)-rad-z0)/st));j<=Math.min(H-1,Math.ceil((Math.max(az,az+ez)+rad-z0)/st));j++)for(let i=Math.max(0,Math.floor((Math.min(ax,ax+ex)-rad-x0)/st));i<=Math.min(W-1,Math.ceil((Math.max(ax,ax+ex)+rad-x0)/st));i++){
      const x=x0+i*st,z=z0+j*st;let t=((x-ax)*ex+(z-az)*ez)/l2;t=t<0?0:t>1?1:t;if(Math.hypot(x-ax-ex*t,z-az-ez*t)<rad){const y=R.Y[q]+(R.Y[q+1]-R.Y[q])*t-dy;if(HF[j*W+i]>y)HF[j*W+i]=y}}}}
  tunnelHills(HF,x0,z0,W,H,st,DW,inside);
  for(let k=0;k<W*H;k++){const h=HF[k];if(h<mn)mn=h;if(h>mx)mx=h;out[k]=Math.max(0,Math.min(65535,Math.round((h+400)*8)))}
  // row-delta encode, then gzip
  const del=new Uint16Array(W*H);for(let j=0;j<H;j++){let p=0;for(let i=0;i<W;i++){const v=out[j*W+i];del[j*W+i]=(v-p)&65535;p=v}}
  const gz=zlib.gzipSync(Buffer.from(del.buffer),{level:9});fs.writeFileSync(`${OUT}/${name}.bin`,gz);if(name==='hmap_lake'||name==='hmap_region')fs.writeFileSync(`${OUT}/${name}.bin.gz`,gz);   // .bin.gz kept for older instructions
  console.log(name,W,'x',H,'step',st,'h',mn.toFixed(0),mx.toFixed(0),'gz',(gz.length/1e6).toFixed(2),'MB',((Date.now()-t0)/1000).toFixed(1)+'s');
  return{name,x0,z0,W,H,st}}
const hi=bake('hmap_lake',-36000,-14000,3041,1121,25);
// the regional grid: the lake region, grown to take in every real-terrain area (start towns far from the lake, the Jura…)
let RX0=-60000,RZ0=-45000,RX1=-60000+2111*90,RZ1=-45000+1277*90;
for(const m of DEMS){RX0=Math.min(RX0,m.x0-3000);RZ0=Math.min(RZ0,m.z0-3000);RX1=Math.max(RX1,m.x0+(m.W-1)*m.st+3000);RZ1=Math.max(RZ1,m.z0+(m.H-1)*m.st+3000)}
RX0=-60000-Math.ceil((-60000-RX0)/90)*90;RZ0=-45000-Math.ceil((-45000-RZ0)/90)*90;
const lo=bake('hmap_region',RX0,RZ0,Math.ceil((RX1-RX0)/90)+1,Math.ceil((RZ1-RZ0)/90)+1,90);
// a 25 m patch for every detailed area (10 m grid) that lies outside the lake grid, so far-away towns get real relief too
const extra=[];
for(const m of DEMS){if(m.fine){const x0=Math.ceil(m.x0/10)*10,z0=Math.ceil(m.z0/10)*10;extra.push(bake('hmap_'+m.name,x0,z0,Math.floor((m.x0+(m.W-1)*m.st-x0)/10),Math.floor((m.z0+(m.H-1)*m.st-z0)/10),10));continue}if(m.st>25)continue;const X1=m.x0+(m.W-1)*m.st,Z1=m.z0+(m.H-1)*m.st;
  const inLake=m.x0>=hi.x0&&X1<=hi.x0+(hi.W-1)*hi.st&&m.z0>=hi.z0&&Z1<=hi.z0+(hi.H-1)*hi.st;if(inLake)continue;
  const x0=Math.floor(m.x0/25)*25,z0=Math.floor(m.z0/25)*25;extra.push(bake('hmap_'+m.name,x0,z0,Math.ceil((X1-x0)/25)+1,Math.ceil((Z1-z0)/25)+1,25))}
fs.writeFileSync(`${OUT}/hmap.json`,JSON.stringify({enc:'u16 (h+400)*8, row-delta, gzip',maps:[hi,lo,...extra]}));
