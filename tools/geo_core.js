// Shared geography at true scale: 1 unit = 1 m, y = 0 is the lake surface (372 m above sea level).
// Used by the offline terrain bake (node) and pasted into the game.
const KM=1000,LON0=6.55,LAT0=46.40;
const P=(lon,lat)=>[(lon-LON0)*76.6*KM,-(lat-LAT0)*111.2*KM];
const sm=(a,b,x)=>{const t=Math.min(1,Math.max(0,(x-a)/(b-a)));return t*t*(3-2*t)};
const hash=(i,j)=>{const h=Math.sin(i*127.1+j*311.7)*43758.5453;return h-Math.floor(h)};
function vn(x,y){const i=Math.floor(x),j=Math.floor(y),fx=x-i,fy=y-j,u=fx*fx*(3-2*fx),v=fy*fy*(3-2*fy),a=hash(i,j),b=hash(i+1,j),c=hash(i,j+1),d=hash(i+1,j+1);return a+(b-a)*u+(c-a)*v+(a-b-c+d)*u*v}
function fbm(x,y){let s=0,a=.5,f=1;for(let o=0;o<5;o++){s+=a*vn(x*f,y*f);f*=2.03;a*=.5}return s/.97}
function ridge(x,y){let s=0,a=.5,f=1;for(let o=0;o<5;o++){s+=a*(1-Math.abs(2*vn(x*f+31,y*f+17)-1));f*=2.1;a*=.5}return s/.97}
// Rhône from the lake to Brig: [lon, lat, valley-floor half-width m, river level above the lake m]
const RHONE_PTS=[[6.866,46.403,2600,0],[6.876,46.392,2600,1],[6.888,46.365,2400,6],[6.894,46.345,2200,12],[6.915,46.320,2000,20],[6.935,46.292,1700,28],[6.952,46.268,1300,34],[6.978,46.247,900,42],[7.002,46.218,260,50],[7.018,46.185,700,62],[7.040,46.142,900,80],
 [7.065,46.108,1100,93],[7.110,46.125,1300,98],[7.180,46.150,1400,104],[7.230,46.172,1400,110],[7.300,46.205,1400,116],[7.360,46.225,1300,120],[7.420,46.250,1100,135],[7.480,46.268,1000,150],[7.535,46.288,950,162],[7.600,46.302,800,215],[7.640,46.310,750,248],
 [7.705,46.305,800,262],[7.800,46.305,850,272],[7.880,46.297,900,280],[7.985,46.316,900,306],[8.040,46.330,800,320]];
function buildRhone(){const C=RHONE_PTS.map(c=>{const p=P(c[0],c[1]);return[p[0],p[1],c[2],c[3]]}),pts=[],SUB=8;
  for(let i=0;i<C.length-1;i++){const a=C[Math.max(0,i-1)],b=C[i],c=C[i+1],d=C[Math.min(C.length-1,i+2)];
    for(let j=0;j<SUB;j++){const t=j/SUB,t2=t*t,t3=t2*t,f=(p0,p1,p2,p3)=>.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t2+(-p0+3*p1-3*p2+p3)*t3);
      pts.push([f(a[0],b[0],c[0],d[0]),f(a[1],b[1],c[1],d[1]),b[2]+(c[2]-b[2])*t,b[3]+(c[3]-b[3])*t])}}
  pts.push(C[C.length-1]);const n=pts.length,X=new Float64Array(n),Z=new Float64Array(n),W=new Float64Array(n),Y=new Float64Array(n),S=new Float64Array(n);
  pts.forEach((p,i)=>{X[i]=p[0];Z[i]=p[1];W[i]=p[2];Y[i]=p[3];if(i)S[i]=S[i-1]+Math.hypot(p[0]-pts[i-1][0],p[1]-pts[i-1][1])});
  let x0=1e9,x1=-1e9,z0=1e9,z1=-1e9;pts.forEach(p=>{x0=Math.min(x0,p[0]);x1=Math.max(x1,p[0]);z0=Math.min(z0,p[1]);z1=Math.max(z1,p[1])});
  const sAt=(lon,lat)=>{const p=P(lon,lat);let b=0,bd=1e18;for(let i=0;i<n;i++){const d=(X[i]-p[0])**2+(Z[i]-p[1])**2;if(d<bd){bd=d;b=i}}return S[b]};
  return{X,Z,W,Y,S,n,box:[x0,x1,z0,z1],sMartigny:sAt(7.065,46.108),sLeuk:sAt(7.64,46.31),sSierre:sAt(7.535,46.288),len:S[n-1]}}
const RHONE=buildRhone(),RW=45;   // river half-width (m)
const FARV={d:1e9};
function valley(x,z){const R=RHONE,b=R.box,M=9000;if(x<b[0]-M||x>b[1]+M||z<b[2]-M||z>b[3]+M)return FARV;
  let bd=1e18,bi=0,bt=0;for(let i=0;i<R.n-1;i++){const ax=R.X[i],az=R.Z[i],ex=R.X[i+1]-ax,ez=R.Z[i+1]-az,L2=ex*ex+ez*ez||1;let t=((x-ax)*ex+(z-az)*ez)/L2;t=t<0?0:t>1?1:t;const px=ax+ex*t,pz=az+ez*t,d=(x-px)**2+(z-pz)**2;if(d<bd){bd=d;bi=i;bt=t}}
  const ex=R.X[bi+1]-R.X[bi],ez=R.Z[bi+1]-R.Z[bi],cx=R.X[bi]+ex*bt,cz=R.Z[bi]+ez*bt,side=Math.sign(ex*(z-cz)-ez*(x-cx))||1;
  return{d:Math.sqrt(bd),s:R.S[bi]+(R.S[bi+1]-R.S[bi])*bt,hw:R.W[bi]+(R.W[bi+1]-R.W[bi])*bt,y:R.Y[bi]+(R.Y[bi+1]-R.Y[bi])*bt,side,cx,cz,dx:ex,dz:ez}}
// summits: lon, lat, altitude (m a.s.l.), footprint radius (m)
const PEAKS=[
 // Prealps above Vevey–Montreux and the Gruyère
 [6.9762,46.4318,2042,2600],[6.9573,46.4425,1875,1300],[6.9785,46.4494,1941,1500],[7.0063,46.5026,2014,2000],[7.0181,46.5487,2002,2300],[7.0048,46.5395,1909,1400],
 [6.9406,46.5800,1514,2600],[6.9612,46.4855,1730,1800],[6.9131,46.4897,1397,1500],[6.9055,46.4800,1360,1000],[7.1500,46.5300,2389,3000],[6.9939,46.3711,2331,2200],
 [7.0700,46.4000,2351,3000],[7.0300,46.4500,2000,2500],[6.8300,46.4970,1080,2600],[7.1000,46.4800,2100,2800],[7.2200,46.5800,2200,3500],[6.9000,46.6100,1200,3000],
 // Chablais and Haute-Savoie
 [6.7220,46.3520,2222,2400],[6.7846,46.3313,2432,2600],[6.8235,46.3555,2172,2100],[6.7900,46.2700,2432,2800],[6.4600,46.1100,1863,2600],[6.5700,46.2600,1600,3200],[6.3340,46.2190,1480,2800],
 [6.6500,46.3000,1700,3200],[6.7200,46.2200,2000,3500],[6.6000,46.1800,1800,3500],[6.8800,46.2500,2300,3000],[6.4800,46.2300,1300,3000],
 // Valais
 [6.9232,46.1609,3257,3400],[7.0569,46.2037,2969,3000],[7.1250,46.2380,3051,3000],[7.1966,46.3036,3210,3500],[7.3600,46.3600,3248,3800],[7.5300,46.4000,3243,3800],[7.8500,46.3900,3934,3800],
 [7.1500,46.1100,2473,2600],[7.3000,45.9400,4314,4500],[7.6100,46.0300,4357,4500],[7.7200,46.1000,4506,4500],[7.8600,46.0900,4545,4500],[6.8652,45.8326,4808,7000],[6.9700,45.9300,4122,4500],
 [7.2800,46.3000,2900,4000],[7.4500,46.3500,2800,4000],[7.6800,46.3700,3000,4000],[7.2000,46.1600,2700,4000],[7.4000,46.1800,2900,4000],[7.6000,46.2200,3000,4000],[7.8000,46.2300,3200,4000],[7.0500,46.0700,2800,4000],[7.9500,46.3800,3500,4000]];
// ridges: polylines of [lon, lat, altitude] with a half-width (m)
const RIDGES=[{p:[[5.94,46.24,1720],[6.02,46.33,1600],[6.10,46.425,1677],[6.20,46.51,1550],[6.31,46.595,1679],[6.42,46.72,1500],[6.54,46.85,1607]],w:3600},
 {p:[[6.155,46.09,1250],[6.21,46.13,1379],[6.245,46.16,1150]],w:1400}];
const PK=PEAKS.map(([lo,la,a,r])=>{const p=P(lo,la);return[p[0],p[1],a-372,r]});
const RG=RIDGES.map(R=>({w:R.w,p:R.p.map(([lo,la,a])=>{const p=P(lo,la);return[p[0],p[1],a-372]})}));
const GRUC=P(7.0826,46.5843),GRUP=P(7.065,46.605);
// terrain height (m above the lake) from the shore distance (negative in the lake) and the north/south chains
function heightFrom(x,z,d,dN,dS){
  if(d<0)return -Math.min(300,3+(-d)*.11);
  const [lon,lat]=[LON0+x/76600,LAT0-z/111200],n=fbm(x*9e-5+7,z*9e-5+3),r=ridge(x*6e-5,z*6e-5),north=sm(-3000,3000,dS-dN);
  // lowland: the Swiss plateau north of the lake, the Genevois and Chablais foothills south
  let h=1.5+sm(0,60,d)*3+(380+260*n)*(1-Math.exp(-d/(4500+2000*north)));
  // Lavaux: the steep terraced slope from Lutry to Vevey
  const lav=sm(6.665,6.700,lon)*(1-sm(6.835,6.870,lon))*north;h+=lav*(230*sm(0,1400,d)+260*sm(1200,3600,d))*(1-sm(4500,7500,d));
  // mountains: an envelope interpolated between the summits, carved into ridges and valleys by ridged noise
  let ws=0,wa=0,cover=1,spike=0;
  for(const[px,pz,a,rr]of PK){const dd2=(x-px)**2+(z-pz)**2,R=rr*3.2;if(dd2>R*R*9)continue;const w=1/Math.pow(dd2+rr*rr,1.3);ws+=w;wa+=w*a;cover*=1-Math.exp(-dd2/(R*R));
    const t=Math.sqrt(dd2)/(rr*.55);if(t<3)spike=Math.max(spike,a*Math.exp(-t*t))}
  for(const R of RG)for(let i=0;i<R.p.length-1;i++){const[a,b]=[R.p[i],R.p[i+1]],ex=b[0]-a[0],ez=b[1]-a[1],L2=ex*ex+ez*ez;let t=((x-a[0])*ex+(z-a[1])*ez)/L2;t=t<0?0:t>1?1:t;
    const dd=Math.hypot(x-a[0]-ex*t,z-a[1]-ez*t),v=(a[2]+(b[2]-a[2])*t)*Math.exp(-Math.pow(dd/R.w,1.8));spike=Math.max(spike,v);cover*=1-Math.exp(-Math.pow(dd/(R.w*1.6),2))}
  const A=1-cover,E=ws>0?wa/ws:0,r2=ridge(x*1.6e-4+3,z*1.6e-4+9);
  let m=A*E*(.32+.5*r*.9+.38*r2);m=Math.max(m,spike*(.88+.16*r2));
  // alpine shoulders: keep the mountains from rising straight off the shore
  {const cap=d*(north>.5?.3:.42)+40;m=m<cap?m:cap+(m-cap)*.08}
  h=Math.max(h,m+h*.25);
  // Riviera hinterland (Vevey, Corsier, Saint-Légier, Blonay, Chailly, Brent, Montreux): a long gentle slope up to the foot of
  // Les Pléiades, from spot heights (Blonay castle 644 m, Chailly ~460 m); Territet/Glion keep the steep wall behind Montreux
  {const rv=sm(6.83,6.85,lon)*(1-sm(6.925,6.94,lon))*sm(46.416,46.424,lat)*(1-sm(46.49,46.505,lat))*north;
   if(rv>0){const D=[0,300,600,1000,1500,2000,2700,3500,4500],Hh=[1,22,50,95,160,215,272,360,520];
     let k=0;while(k<D.length-2&&d>D[k+1])k++;const t=Math.min(1,(d-D[k])/(D[k+1]-D[k]));let pr=Hh[k]+(Hh[k+1]-Hh[k])*t+(n-.5)*(4+d*.012);
     const east=sm(6.905,6.925,lon),prE=.9+sm(0,40,d)*1.1+.052*d+4.2e-5*d*d+(n-.5)*5;pr=pr*(1-east)+prE*east;
     const w=rv*(1-sm(3600+(1-east)*0-east*2250,5000-east*3650,d));h=h*(1-w)+Math.min(h,pr)*w}}
  // Gruyère plain round Bulle and Gruyères
  {const dx=(x-GRUP[0])/5200,dz=(z-GRUP[1])/8200,e=Math.hypot(dx,dz);if(e<1.6){const w=1-sm(.75,1.5,e);h=h*(1-w)+(338+(n-.5)*14)*w}}
  // Rhône valley: flat floor at the river's level, walls rising to the mountains, river channel
  {const V=valley(x,z);if(V.d<1e8){const fl=V.y+3+(n-.5)*2.5;const k=sm(V.hw,V.hw+3800,V.d);h=fl+(Math.max(h,fl)-fl)*k;if(V.d<RW+260)h=Math.min(h,V.y-5+8*sm(RW+90,RW+260,V.d))}}
  return h}
if(typeof module!=='undefined')module.exports={P,sm,hash,vn,fbm,ridge,RHONE,RW,valley,heightFrom,PK,RG,GRUC};
