# Procedural facade, roof and material textures for Montreux (no photos copied: drawn from scratch).
from PIL import Image, ImageDraw, ImageFilter
import random, math
R=random.Random(7)
import os as _os
OUT=_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),'tex')+'/';_os.makedirs(OUT,exist_ok=True)
def noise_fill(im, base, amp, grain=1):
    px=im.load();w,h=im.size
    for y in range(h):
        for x in range(w):
            n=(R.random()-.5)*amp
            px[x,y]=tuple(max(0,min(255,int(c+n))) for c in base)
def speckle(d,w,h,cols,n,s=(1,4)):
    for _ in range(n):
        x=R.randrange(w);y=R.randrange(h);r=R.uniform(*s);d.ellipse([x-r,y-r,x+r,y+r],fill=R.choice(cols))
def plaster(w,h,base,amp=10,stain=True):
    im=Image.new('RGB',(w,h),base);noise_fill(im,base,amp)
    im=im.filter(ImageFilter.GaussianBlur(.6))
    if stain:
        ov=Image.new('L',(w,h),0);dd=ImageDraw.Draw(ov)
        for _ in range(14):
            x=R.randrange(w);dd.rectangle([x,0,x+R.randrange(6,30),h],fill=R.randrange(6,22))
        ov=ov.filter(ImageFilter.GaussianBlur(10));dark=Image.new('RGB',(w,h),(60,55,48));im=Image.composite(dark,im,ov)
    return im
def window(d,x0,y0,x1,y1,frame=(242,240,232),glass=((40,52,62),(78,96,110)),mull=True,sash=6):
    d.rectangle([x0,y0,x1,y1],fill=frame)
    gx0,gy0,gx1,gy1=x0+sash,y0+sash,x1-sash,y1-sash
    for yy in range(gy0,gy1):
        t=(yy-gy0)/max(1,gy1-gy0);c=tuple(int(glass[0][i]*(1-t)+glass[1][i]*t) for i in range(3));d.line([gx0,yy,gx1,yy],fill=c)
    # sky reflection streak
    d.polygon([(gx0,gy0),(gx0+(gx1-gx0)*.45,gy0),(gx0,gy0+(gy1-gy0)*.4)],fill=(120,140,155))
    if mull:
        mx=(gx0+gx1)//2;d.rectangle([mx-3,gy0,mx+3,gy1],fill=frame)
        for k in (1,2):
            my=gy0+(gy1-gy0)*k//3;d.rectangle([gx0,my-2,gx1,my+2],fill=frame)
def shutters(d,x0,y0,x1,y1,col,w):
    for sx in (x0-w-4,x1+4):
        d.rectangle([sx,y0,sx+w,y1],fill=col)
        dk=tuple(int(c*.72) for c in col)
        for yy in range(y0+6,y1-4,9):d.line([sx+3,yy,sx+w-3,yy+3],fill=dk,width=2)
def railing(d,x0,y,x1,h,col=(28,30,32)):
    d.rectangle([x0,y,x1,y+5],fill=col);d.rectangle([x0,y+h-4,x1,y+h],fill=col)
    for xx in range(x0,x1,10):d.line([xx,y,xx,y+h],fill=col,width=2)
    for xx in range(x0+5,x1,20):d.ellipse([xx-5,y+h//2-7,xx+5,y+h//2+7],outline=col,width=2)
# ---- facade tiles: one bay x one storey (512 x 512)
def facade(name,base,trim,shut=None,balcony=False,french=True,keystone=True,quoin=False,arch=False):
    W=H=512;im=plaster(W,H,base);d=ImageDraw.Draw(im)
    # string course at the floor line
    d.rectangle([0,0,W,14],fill=trim);d.rectangle([0,14,W,18],fill=tuple(int(c*.8) for c in trim))
    wx0,wx1=W//2-78,W//2+78;wy0,wy1=(110,470) if french else (150,400)
    # stone surround
    d.rectangle([wx0-22,wy0-26,wx1+22,wy1+8],fill=trim)
    if arch:d.pieslice([wx0-22,wy0-110,wx1+22,wy0+60],180,360,fill=trim)
    if keystone:d.polygon([(W//2-16,wy0-44),(W//2+16,wy0-44),(W//2+10,wy0-10),(W//2-10,wy0-10)],fill=tuple(min(255,c+8) for c in trim))
    d.rectangle([wx0-34,wy0-40,wx1+34,wy0-26],fill=trim)   # pediment ledge
    if shut:shutters(d,wx0-6,wy0,wx1+6,wy1,shut,70)
    window(d,wx0,wy0,wx1,wy1)
    if balcony:
        d.rectangle([wx0-48,wy1-4,wx1+48,wy1+14],fill=tuple(int(c*.85) for c in trim));railing(d,wx0-44,wy1-96,wx1+44,92)
    else:
        d.rectangle([wx0-30,wy1+4,wx1+30,wy1+18],fill=trim)
    if quoin:
        for k,yy in enumerate(range(20,H,46)):d.rectangle([0,yy,40 if k%2 else 60,yy+40],fill=trim);d.rectangle([W-(40 if k%2 else 60),yy,W,yy+40],fill=trim)
    im=im.filter(ImageFilter.GaussianBlur(.4));im.save(OUT+name+'.png')
facade('fac_palace',(226,201,143),(236,228,210),balcony=True)
facade('fac_majestic',(236,229,214),(246,242,232),balcony=True)
facade('fac_eden',(232,214,160),(244,236,218),balcony=False,arch=True)
facade('fac_riviera',(232,196,176),(242,232,220),shut=(64,98,72))
facade('fac_riviera2',(222,210,186),(240,234,222),shut=(120,62,44),balcony=True)
facade('fac_villa',(214,212,204),(236,234,228),shut=(70,104,84),french=False,quoin=True)
facade('fac_vigneron',(196,182,158),(214,204,186),shut=(110,72,40),french=False,keystone=False)
# modern block: ribbon windows and balcony slab
def modern(name,base,glass_band=True):
    W=H=512;im=plaster(W,H,base,6,False);d=ImageDraw.Draw(im)
    d.rectangle([0,330,W,370],fill=tuple(int(c*.92) for c in base))
    window(d,20,90,W-20,320,frame=(70,72,76),mull=False,sash=4)
    for x in range(20,W-20,123):d.rectangle([x-3,90,x+3,320],fill=(70,72,76))
    railing(d,0,250,W,80,col=(200,204,208))
    im.save(OUT+name+'.png')
modern('fac_modern',(232,232,228));modern('fac_modern2',(214,206,194))
# casino: dark glazing with white concrete bands
im=Image.new('RGB',(512,512),(222,222,218));d=ImageDraw.Draw(im);noise_fill(im,(222,222,218),8);d=ImageDraw.Draw(im)
window(d,0,120,512,470,frame=(40,42,44),glass=((25,32,40),(60,72,84)),mull=False,sash=0)
for x in range(0,512,128):d.rectangle([x,120,x+5,470],fill=(40,42,44))
im.save(OUT+'fac_casino.png')
# shopfront ground floor
def shop(name,base):
    W=H=512;im=plaster(W,H,base,8,False);d=ImageDraw.Draw(im)
    window(d,40,120,W-40,500,frame=(52,54,58),mull=False,sash=10);d.rectangle([20,70,W-20,112],fill=(150,30,34) if R.random()<.5 else (36,60,92))
    im.save(OUT+name+'.png')
shop('fac_shop',(230,222,206))
# ---- roofs
def tiles(name,cols,rows=8,slate=False):
    W=H=512;im=Image.new('RGB',(W,H),(40,40,40));d=ImageDraw.Draw(im)
    rh=H//rows
    for r in range(rows):
        off=(r%2)*(32 if slate else 24)
        tw=64 if slate else 48
        for k in range(-1,W//tw+1):
            c=R.choice(cols);x=k*tw+off;y=r*rh
            if slate:d.rectangle([x+1,y+1,x+tw-2,y+rh+6],fill=c)
            else:
                d.rounded_rectangle([x+1,y,x+tw-2,y+rh+8],radius=10,fill=c)
                d.line([x+tw//2,y+4,x+tw//2,y+rh],fill=tuple(int(v*.85) for v in c),width=3)
            d.line([x,y+rh+6,x+tw,y+rh+6],fill=(30,30,30),width=3)
    im=im.filter(ImageFilter.GaussianBlur(.5));im.save(OUT+name+'.png')
tiles('roof_slate',[(70,76,84),(82,88,96),(62,68,76),(90,94,100)],rows=10,slate=True)
tiles('roof_tile',[(150,74,48),(164,86,56),(136,66,44),(176,98,64),(122,60,42)],rows=8)
tiles('roof_tile_old',[(128,82,60),(112,74,56),(140,94,70),(104,70,52)],rows=8)
# stone (church, quay walls, old town), copper, cast iron paint, bronze, pavement
def stone(name,base,var,bw=(40,90),bh=(26,44)):
    W=H=512;im=Image.new('RGB',(W,H),tuple(int(c*.7) for c in base));d=ImageDraw.Draw(im)
    y=0
    while y<H:
        h=R.randint(*bh);x=-R.randint(0,40)
        while x<W:
            w=R.randint(*bw);dv=R.randint(-var,var);c=tuple(max(0,min(255,b+dv+R.randint(-3,3))) for b in base);d.rectangle([x+2,y+2,x+w-2,y+h-2],fill=c);x+=w
        y+=h
    im=im.filter(ImageFilter.GaussianBlur(.7));im.save(OUT+name+'.png')
stone('stone_church',(176,168,150),18);stone('stone_quay',(150,146,138),14,(60,120),(30,50));stone('pave',(148,146,140),12,(30,50),(30,50))
im=Image.new('RGB',(256,256),(70,128,112));noise_fill(im,(70,128,112),24);im.save(OUT+'copper.png')
im=Image.new('RGB',(256,256),(46,66,60));noise_fill(im,(46,66,60),10);im.save(OUT+'iron.png')
im=Image.new('RGB',(256,256),(96,72,44));noise_fill(im,(96,72,44),26);im=im.filter(ImageFilter.GaussianBlur(1.2));im.save(OUT+'bronze.png')
print('textures ok')

# flower bed: dense blooms over leaves
im=Image.new('RGB',(512,512),(34,70,22));noise_fill(im,(34,70,22),30);d=ImageDraw.Draw(im)
speckle(d,512,512,[(48,96,30),(26,58,18)],3000,(2,5))
speckle(d,512,512,[(196,22,34),(214,40,52),(236,186,30),(240,236,226),(170,60,140),(226,110,40)],2600,(2,4))
im.save(OUT+'flowers.png')
# ---- Blonay: castle plaster with small stone-framed windows, bare keep masonry with slits, barn planks
def castle(name,base,trim,win=True,slit=False,stonewall=False):
    W=H=512
    if stonewall:
        im=Image.new('RGB',(W,H),tuple(int(c*.7) for c in base));d=ImageDraw.Draw(im);y=0
        while y<H:
            h=R.randint(22,40);x=-R.randint(0,30)
            while x<W:
                w=R.randint(30,80);dv=R.randint(-20,20);c=tuple(max(0,min(255,b+dv+R.randint(-3,3))) for b in base);d.rectangle([x+2,y+2,x+w-2,y+h-2],fill=c);x+=w
            y+=h
    else:
        im=plaster(W,H,base,14);d=ImageDraw.Draw(im)
    if win:
        x0,x1,y0,y1=W//2-50,W//2+50,170,390
        d.rectangle([x0-16,y0-16,x1+16,y1+16],fill=trim);window(d,x0,y0,x1,y1,frame=(214,206,190),mull=True,sash=5)
        d.rectangle([x0-16,(y0+y1)//2-6,x1+16,(y0+y1)//2+6],fill=trim);d.rectangle([W//2-6,y0-16,W//2+6,y1+16],fill=trim)
    if slit:
        for sx in (W//2,):
            d.rectangle([sx-10,150,sx+10,380],fill=trim);d.rectangle([sx-4,160,sx+4,370],fill=(20,18,16))
    im.filter(ImageFilter.GaussianBlur(.5)).save(OUT+name+'.png')
castle('fac_castle',(196,186,166),(160,150,132))
castle('fac_keep',(160,150,132),(130,122,108),win=False,slit=True,stonewall=True)
castle('fac_keep_w',(160,150,132),(130,122,108),win=True,stonewall=True)
im=Image.new('RGB',(512,512),(104,70,40));d=ImageDraw.Draw(im)
for x in range(0,512,32):
    c=tuple(max(0,v+R.randint(-14,14)) for v in (104,70,40));d.rectangle([x,0,x+30,512],fill=c);d.line([x+31,0,x+31,512],fill=(50,32,18),width=2)
noise_fill  # keep
im.filter(ImageFilter.GaussianBlur(.6)).save(OUT+'planks.png')
print('blonay textures ok')
# ---- Chillon: lime-rendered stone with patches of bare masonry, one small window per tile
def chillon_wall(name, win):
    W=H=512;im=plaster(W,H,(186,180,166),18);d=ImageDraw.Draw(im)
    for _ in range(9):
        x=R.randrange(W);y=R.randrange(H);w=R.randint(40,140);h=R.randint(20,70)
        for yy in range(y,y+h,14):
            for xx in range(x+R.randint(0,10),x+w,24):d.rectangle([xx,yy,xx+20,yy+11],fill=tuple(R.randint(140,175) for _ in range(3)))
    if win:
        x0=R.randint(140,300);y0=200
        d.rectangle([x0-8,y0-8,x0+58,y0+98],fill=(170,162,146));window(d,x0,y0,x0+50,y0+90,frame=(60,50,40),mull=True,sash=3)
    im.filter(ImageFilter.GaussianBlur(.8)).save(OUT+name+'.png')
chillon_wall('fac_chillon',True);chillon_wall('chillon_plain',False)
print('chillon textures ok')

im=Image.new('RGB',(256,256),(92,78,60));d=ImageDraw.Draw(im)
for y in range(0,256,10):
    for x in range(-10,256,18):
        xx=x+(y//10%2)*9;c=tuple(max(0,v+R.randint(-18,18)) for v in (92,78,60));d.polygon([(xx,y),(xx+16,y),(xx+8,y+12)],fill=c)
im.filter(ImageFilter.GaussianBlur(.7)).save(OUT+'bark_palm.png');print('palm bark ok')
# ---- Geneva: flower-clock dial, striped awning, pale limestone
import math as _m
W=H=1024;im=Image.new('RGB',(W,H),(40,92,30));d=ImageDraw.Draw(im);c=W/2
speckle(d,W,H,[(52,110,36),(30,76,22)],9000,(2,5))
for r,col in ((500,(214,40,52)),(470,(46,104,34)),(300,(240,236,226)),(250,(236,186,30)),(120,(170,60,140)),(70,(46,104,34))):
    d.ellipse([c-r,c-r,c+r,c+r],fill=col)
    if col!=(46,104,34):
        for _ in range(int(r*6)):
            a=R.random()*6.283;rr=r*_m.sqrt(R.random());x=c+rr*_m.cos(a);y=c+rr*_m.sin(a);s=R.uniform(2,4);d.ellipse([x-s,y-s,x+s,y+s],fill=tuple(max(0,min(255,v+R.randint(-30,30))) for v in col))
for k in range(12):
    a=k/12*6.283-1.5708;x=c+390*_m.cos(a);y=c+390*_m.sin(a);s=34 if k%3==0 else 22
    d.ellipse([x-s,y-s,x+s,y+s],fill=(250,250,245) if k%3 else (30,30,120))
im.filter(ImageFilter.GaussianBlur(.6)).save(OUT+'clock_dial.png')
im=Image.new('RGB',(256,256),(250,250,250));d=ImageDraw.Draw(im)
for x in range(0,256,64):d.rectangle([x,0,x+31,256],fill=(30,70,150))
im.save(OUT+'awning_bw.png')
stone('stone_geneva',(196,190,176),10,(50,110),(30,46))
print('geneva textures ok')
