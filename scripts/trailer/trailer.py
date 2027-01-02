import sys,os,math,subprocess,glob,functools,json
sys.path.insert(0,'/home/claude/igautomation/scripts')
import cv2,numpy as np
import grillbibel_reel as gr, grillbibel_daten as gd, grillbibel_vorgang as vg
from grillbibel_reel import text,drauf,weich,BEBAS,MONO,CREME,ORANGE,W,H
cv2.setNumThreads(1)
REPO='/home/claude/repo/'; FPS=30; DAUER=61.9; BEAT=60/110
VT={'01':.7,'02':4.0,'03':7.3,'04':15.5,'05':25.9,'06':30.6,'07':38.15,'08':42.6,'09':48.0,'10':55.5}
rng=np.random.default_rng(7)
def sanft(x): x=min(1,max(0,x)); return x*x*(3-2*x)
# ---------- Bausteine ----------
GL=gr.abdunkeln(cv2.imread(gd.ASSETS+'/hintergrund/grill.jpg'),.3,.4)
FUNKEN=[(rng.uniform(0,W),rng.uniform(0,H),rng.uniform(250,700),rng.uniform(0,6),rng.uniform(1.6,4.5)) for _ in range(70)]
def glut(fr,t,st):
    lay=np.zeros((H//2,W//2,3),np.uint8)
    for x,y,v,ph,r in FUNKEN:
        yy,xx=(y-v*t)%H,x+34*math.sin(t*3+ph); b=st*(.5+.5*math.sin(t*9+ph*3))*(yy/H)**.5
        cv2.circle(lay,(int(xx*4),int(yy*4)),int(r*6),(int(50*b),int(150*b),int(255*b)),-1,cv2.LINE_AA,3)
    lay=cv2.add(lay,cv2.GaussianBlur(lay,(0,0),5)); return cv2.add(fr,cv2.resize(lay,(W,H)))
def rau(h,w,sy,sx):
    a=np.tile(rng.random((h,w)).astype(np.float32),(3,3)); a=cv2.GaussianBlur(a,(0,0),sigmaX=sx,sigmaY=sy)[h:2*h,w:2*w]; return (a-a.min())/(a.max()-a.min())
N1=rau(256,136,9,2.6);N2=rau(256,136,22,6);N3=rau(256,136,4,1.6)
xs=np.linspace(0,1,256)
LUT=np.stack([np.interp(xs,[0,.5,.8,1],[0,4,22,84]),np.interp(xs,[0,.3,.6,.85,1],[0,16,84,160,212]),np.interp(xs,[0,.2,.5,1],[0,120,232,255])],1).astype(np.uint8)
XG=np.arange(136,dtype=np.float32)[None].repeat(240,0);YG=np.arange(240,dtype=np.float32)[:,None].repeat(136,1)
def flammen(fr,t,st,hoch=.5):
    """Lodernde Flammenzungen vom unteren Rand, hoch = Anteil der Bildhoehe."""
    h=(1-np.linspace(0,1,240))[:,None]
    z=lambda n,v:np.take(n,(np.arange(240)+int(t*v))%256,0)
    f=.5*z(N1,330)+.42*z(N2,210)+.16*z(N3,420)
    f=cv2.remap(f.astype(np.float32),XG+3.2*np.sin(YG*.075+t*7)*h.astype(np.float32),YG,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    i=np.clip((f*1.42-.34-.62*(h/hoch)**.9)*1.75,0,1)*st
    c=cv2.GaussianBlur(cv2.resize(LUT[(i*255).astype(np.uint8)],(W,H),interpolation=cv2.INTER_CUBIC),(0,0),4)
    return cv2.add(fr,cv2.multiply(c,255-fr,scale=1/255))
@functools.lru_cache(40)
def foto(n):
    a=cv2.imread(REPO+n); return a
def kb(n,p,z0=1.0,z1=1.14,dx=0,dy=0,w=W,h=H,fx=.5,fy=.5):
    """Foto formatfuellend mit Kamerafahrt."""
    a=foto(n); ih,iw=a.shape[:2]; s=max(w/iw,h/ih)*(z0+(z1-z0)*p)
    cx=iw*fx+dx*p*iw; cy=ih*fy+dy*p*ih
    cx=min(iw-w/2/s,max(w/2/s,cx)); cy=min(ih-h/2/s,max(h/2/s,cy))
    return cv2.warpAffine(a,np.float32([[s,0,w/2-cx*s],[0,s,h/2-cy*s]]),(w,h),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
VIG=None
def vig(fr,st=.55):
    global VIG
    if VIG is None:
        y,x=np.mgrid[0:H,0:W].astype(np.float32); VIG=np.clip(np.hypot((x-W/2)/(W*.78),(y-H/2)/(H*.66)),0,1)**2
    return cv2.multiply(fr,cv2.merge([(255*(1-st*VIG)).astype(np.uint8)]*3),scale=1/255)
def dunkel(fr,f): return cv2.convertScaleAbs(fr,alpha=f)
def verlauf(fr,oben=.8,bis=.42):
    g=(255*(1-oben*np.clip(1-np.linspace(0,1,H)/bis,0,1)**.8)).astype(np.uint8)
    return cv2.multiply(fr,cv2.merge([np.repeat(g[:,None],W,1)]*3),scale=1/255)
@functools.lru_cache(None)
def T(s,g=230,farbe=CREME,unter=None,breite=960):
    z=[(s_,BEBAS,g,farbe,22) for s_ in s.split('|')]
    if unter: z[-1]=z[-1][:4]+(34,); z.append((unter,MONO,50,ORANGE,0))
    return text(z,breite)
def wort(fr,s,t,a,b,y,g=230,farbe=CREME,unter=None,art='pop'):
    if not a<=t<b: return fr
    q=t-a; sp=T(s,g,farbe,unter)
    gr_=1+.55*(1-weich(q/.16)) if art=='pop' else 1
    wack=0
    deck=min(1,q/.06)*min(1,(b-t)/.10)
    dy=0 if art=='pop' else 70*(1-weich(q/.25))
    return drauf(fr,sp,W/2,y+dy,gr_,wack,deck)
def blitz(fr,t,a,st=.8,d=.16):
    q=t-a
    return cv2.addWeighted(fr,1,np.full_like(fr,(120,190,255)),st*(1-q/d),0) if 0<=q<d else fr
def puls(t,st=.02): return 1+st*math.exp(-((t%BEAT)/BEAT)*6)
# ---------- Handy ----------
SW,SH=720,1559
def rr(w,h,r):
    m=np.zeros((h*2,w*2),np.uint8);r*=2;cv2.rectangle(m,(r,0),(w*2-r,h*2),255,-1);cv2.rectangle(m,(0,r),(w*2,h*2-r),255,-1)
    for x in (r,w*2-r):
        for y in (r,h*2-r): cv2.circle(m,(x,y),r,255,-1)
    return cv2.resize(m,(w,h),interpolation=cv2.INTER_AREA)
RAND=20; PW,PH=SW+2*RAND,SH+2*RAND
KOERPER=rr(PW,PH,92); SCH=rr(SW,SH,74)
def handy(frame):
    b=np.zeros((PH,PW,4),np.uint8); b[...,:3]=(26,28,32); b[...,3]=KOERPER
    innen=cv2.erode(KOERPER,np.ones((7,7),np.uint8)); kante=cv2.subtract(KOERPER,innen)>60; b[kante,:3]=(104,112,122)
    s=cv2.resize(frame,(SW,SH),interpolation=cv2.INTER_AREA if frame.shape[1]>SW else cv2.INTER_CUBIC)
    a=cv2.merge([SCH]*3); t=b[RAND:RAND+SH,RAND:RAND+SW,:3]
    b[RAND:RAND+SH,RAND:RAND+SW,:3]=cv2.add(cv2.multiply(s,a,scale=1/255),cv2.multiply(t,255-a,scale=1/255))
    cv2.circle(b,(PW//2,RAND+30),12,(8,8,8,255),-1,cv2.LINE_AA)
    b[...,:3]=cv2.multiply(b[...,:3],cv2.merge([b[...,3]]*3),scale=1/255)
    return b
def stelle(fr,ph,cx,cy,gr_,gier,neig=0):
    """Handy leicht im Raum gedreht (gier links/rechts, neig vor/zurueck)."""
    h,w=ph.shape[:2]; f=2600; g,n=math.radians(gier),math.radians(neig); pts=[]
    for x,y in((-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)):
        x*=gr_;y*=gr_; X=x*math.cos(g);Z=x*math.sin(g); Y=y*math.cos(n)-Z*math.sin(n); Z=y*math.sin(n)+Z*math.cos(n)
        k=f/(f+Z); pts.append((cx+X*k,cy+Y*k))
    M=cv2.getPerspectiveTransform(np.float32([(0,0),(w,0),(w,h),(0,h)]),np.float32(pts))
    s=cv2.warpPerspective(ph,M,(W,H),flags=cv2.INTER_LINEAR)
    q=np.roll(cv2.GaussianBlur(cv2.resize(s[...,3],(W//4,H//4)),(0,0),12),(16,0),(0,1))
    fr=cv2.multiply(fr,cv2.merge([255-cv2.convertScaleAbs(cv2.resize(q,(W,H)),alpha=.75)]*3),scale=1/255)
    return cv2.add(cv2.multiply(fr,cv2.merge([255-s[...,3]]*3),scale=1/255),s[...,:3])
NF={o:len(glob.glob(f'/tmp/tr/{o}/*.jpg')) for o in 'ABC'}
def film(o,i): return cv2.imread(f'/tmp/tr/{o}/{min(NF[o]-1,max(0,int(i))):04d}.jpg')
def tipp(f,x,y,q):
    """Fingertipp auf der Aufnahme (CSS-Punkte)."""
    if 0<=q<.45:
        s=f.shape[1]/412; o=f.copy(); cv2.circle(o,(int(x*s),int(y*s)),int((16+26*q)*s),(40,90,255),-1,cv2.LINE_AA)
        f=cv2.addWeighted(o,.5*(1-q/.45),f,1-.5*(1-q/.45),0)
    return f
BGH=cv2.GaussianBlur(GL,(0,0),9)
def hinter(t):
    s=1.06+.03*math.sin(t*.5); m=cv2.getRotationMatrix2D((W/2,H/2),0,s); m[1,2]+=10*math.sin(t*.7)
    return glut(vig(dunkel(cv2.warpAffine(BGH,m,(W,H)),.72),.7),t,.8)
# ---------- Kochszenen ----------
RZ={r['url']:r for r in gd.lade_rezepte(REPO+'rezepte.json')}
@functools.lru_cache(None)
def reel(u): return gr.baue(RZ[u],REPO+RZ[u]['bild'])
def koch(u,i,q):
    r=reel(u); return r.szenen[i][1].bild(q,r.laengen[i])
# ---------- Szenen ----------
MOS=None
def mosaik():
    global MOS
    if MOS is None:
        sp,ze,g=8,12,216; n=[x['bild'] for x in RZ.values()]; rr_=np.random.default_rng(3); l=list(rr_.permutation(n))
        while len(l)<sp*ze: l+=list(rr_.permutation(n))
        MOS=np.zeros((ze*g,sp*g,3),np.uint8)
        for i in range(sp*ze):
            a=foto(l[i]); h,w=a.shape[:2]; k=min(h,w); a=a[(h-k)//2:(h+k)//2,(w-k)//2:(w+k)//2]
            y,x=divmod(i,sp); MOS[y*g+4:(y+1)*g-4,x*g+4:(x+1)*g-4]=cv2.resize(a,(g-8,g-8),interpolation=cv2.INTER_AREA)
    return MOS
S5=5.4545; S_B=40.40; S_E=60.0
FOTOS=[(30.0,'ribs.jpg'),(31.0909,'ribs-kohle.jpg'),(32.1818,'ribs-dutch.jpg') ,(32.7273,'cowboysteak.jpg'),(33.8182,'steak-gas.jpg'),(34.9091,'kentuckybourbonsauce.jpg'),(36.0,'mangochilimayo.jpg'),(37.0909,'bierbbqsauce.jpg')]
def bild(t):
    if t<S5-.0:                                   # 1 Hook
        if t<4.0:
            p=t/4
            fr=kb('flammlachs.jpg',0) if False else kb('cowboysteak.jpg',p,1.55,1.25,fx=.42,fy=.42)
            fr=vig(dunkel(fr,.45+.35*sanft(t/1.2)),.8)
            fr=flammen(fr,t,.5+.5*sanft(t/1.2),.34); fr=glut(fr,t,1.0)
            fr=verlauf(fr,.75,.55)
            fr=wort(fr,'SCHLUSS MIT',t,.72,3.9,560,210,art='pop')
            fr=wort(fr,'GRILLEN',t,1.25,3.9,790,360,art='pop')
            fr=wort(fr,'NACH GEFÜHL!',t,1.85,3.9,1040,250,ORANGE)
            if t>3.75: fr=dunkel(fr,max(0,1-(t-3.75)/.25))
        else:
            fr=glut(np.zeros((H,W,3),np.uint8),t,.9*sanft((t-4)/.6))
            fr=wort(fr,'DAS HIER ...',t,4.13,5.0,900,220)
            fr=wort(fr,'... IST',t,5.05,S5,900,220)
        return fr
    if t<7.05:                                    # 2 Logo
        q=t-S5
        fr=vig(dunkel(kb('hero.jpg',q/1.6,1.25,1.05),.42),.8)
        fr=flammen(fr,t,1,.62); fr=glut(fr,t,1.2)
        g=puls(q,.03)*(1+.5*(1-weich(q/.2)))
        fr=drauf(fr,T('DIE|GRILLBIBEL',400),W/2,860,g)
        fr=wort(fr,'KOHLE · GAS · GEDULD',t,S5+.45,7.05,1235,92,ORANGE,art='hoch')
        return blitz(fr,t,S5,1,.3)
    if t<21.25:                                   # 3+4 Handy
        q=t-7.05; fr=hinter(t)
        if t<15.3: f=film('A',(t-7.0)*30)
        elif t<18.2:
            i=(t-15.3)*30; f=film('B',i); f=tipp(f,206,449,t-15.85) if t<16.3 else tipp(f,360,449,t-16.42) if t<16.9 else tipp(f,206,430,t-17.85)
        else: f=film('B',87+(t-18.2)*30)
        rein=weich(q/.6); gier=-26*(1-rein)+9*math.sin((t-7)*.55)-3; zoom=.98+.05*sanft((t-18.2)/.5)
        fr=stelle(fr,handy(f),W/2,1235+900*(1-rein),zoom*puls(t,.008),gier,5*math.sin(t*.6))
        fr=verlauf(fr,.85,.2)
        z=VT['03']; Y=285
        for s,a,b in(('FLEISCH',0,.78),('FISCH',.82,1.45),('BEILAGEN',1.5,2.15),('SOSSEN',2.2,2.95)): fr=wort(fr,s,t,z+a,z+b,Y,250,ORANGE if s in('FISCH','SOSSEN') else CREME)
        fr=wort(fr,'ALLES AN EINEM ORT',t,z+3.0,z+5.05,Y,200)
        fr=wort(fr,'KOSTENLOS',t,z+5.15,z+6.5,Y,250,ORANGE); fr=wort(fr,'OHNE ANMELDUNG',t,z+6.58,z+8.0,Y,210)
        z=VT['04']
        fr=wort(fr,'SUCH DIR DEIN|REZEPT AUS',t,z+.05,z+1.72,Y,165); fr=wort(fr,'UND LEG LOS!',t,z+1.78,z+2.95,Y,230,ORANGE)
        fr=wort(fr,'GENAUE ZUTATEN',t,z+3.05,z+4.3,Y,215); fr=wort(fr,'GENAUE ZEITEN',t,z+4.38,z+5.72,Y,215)
        return blitz(blitz(fr,t,7.05,.5),t,18.2,.35)
    if t<23.64:                                   # 4b Kerntemperatur
        q=t-21.25; fr=koch('steak',1,.02+q*.82)
        p=sanft((q-.1)/1.8); fr=verlauf(fr,.7,.4)
        fr=wort(fr,'DIE PERFEKTE|KERNTEMPERATUR',t,21.25,23.64,330,190)
        fr=drauf(fr,text([(f'{int(round(12+42*p))} °C',BEBAS,330,ORANGE if p>=1 else CREME,0)]),W/2,1560,1+.14*math.exp(-max(0,q-1.9)*7)*(q>1.9))
        return blitz(fr,t,21.25,.6)
    if t<25.6:                                    # 4c Schritt fuer Schritt
        L=[('gegrillte-salatherzen',2,.35),('mango-chili-mayo',1,.35),('schaschlik',2,.5),('spare-ribs',3,.55)]
        k=min(3,int((t-23.64)/.49)); u,i,o=L[k]; q=t-23.64-k*.49
        fr=verlauf(koch(u,i,o+q*1.5),.75,.4)
        fr=wort(fr,'SCHRITT|FÜR SCHRITT',t,23.68,25.6,330,230)
        return blitz(fr,t,23.64+k*.49,.45,.1)
    if t<30.0:                                    # 5 Methoden
        fr=np.zeros((H,W,3),np.uint8); hh=H//3
        for k,(n,s,a) in enumerate((('brisket-gas.jpg','GASGRILL',26.5),('brisket-kohle.jpg','HOLZKOHLE',27.45),('brisket-dutch.jpg','DUTCH OVEN',28.5))):
            e=weich((t-25.6-k*.10)/.35); an=sanft((t-a)/.15); x=int((1-e)*W*(1 if k%2 else -1))
            p=kb(n,(t-25.6)/4.4,1.02,1.16,w=W,h=hh-8); p=dunkel(p,.34+.52*an)
            M=np.float32([[1,0,x],[0,1,0]]); fr[k*hh+4:k*hh+hh-4]=cv2.warpAffine(p,M,(W,hh-8))
        for k,(s,a) in enumerate((('GASGRILL',26.5),('HOLZKOHLE',27.45),('DUTCH OVEN',28.5))):
            fr=wort(fr,s,t,a,30.1,k*hh+hh//2+(60 if k==0 else 0),235,ORANGE if k==1 else CREME)
        return blitz(glut(fr,t,.7),t,25.6,.5)
    if t<38.55:                                   # 6 Foto-Gewitter
        k=max(i for i,(a,_) in enumerate(FOTOS) if t>=a); a,n=FOTOS[k]; e=FOTOS[k+1][0] if k+1<len(FOTOS) else 38.55
        q=t-a; p=q/(e-a); auf=k%2==0
        fr=kb(n,p,1.0 if auf else 1.22,1.2 if auf else 1.03,dx=.05*(1 if auf else -1))
        fr=cv2.convertScaleAbs(fr,alpha=1.04); m=cv2.getRotationMatrix2D((W/2,H/2),0,puls(t,.025)); fr=cv2.warpAffine(fr,m,(W,H),borderMode=cv2.BORDER_REFLECT)
        fr=glut(verlauf(vig(fr,.6),.85,.42),t,.9); z=VT['06']; Y=430
        fr=wort(fr,'RIBS,|DIE VOM KNOCHEN|FALLEN',t,z,z+2.1,Y,210); fr=wort(fr,'STEAKS|AUF DEN PUNKT',t,z+2.18,z+4.35,Y,250,ORANGE); fr=wort(fr,'SOSSEN,|DIE SÜCHTIG|MACHEN',t,z+4.72,38.5,Y,230)
        return blitz(fr,t,a,.55,.14)
    if t<S_B:                                     # 7 Ruhe
        q=t-38.55; fr=glut(np.zeros((H,W,3),np.uint8),t,.9)
        fr=wort(fr,'ABER DAS BESTE|AN DER GRILLBIBEL?',t,38.58,40.2,880,190)
        return fr
    if t<42.45:
        q=t-S_B; fr=vig(dunkel(kb('cat-rind.jpg',q/2,1.3,1.1),.35),.8); fr=flammen(fr,t,1,.75); fr=glut(fr,t,1.3)
        fr=drauf(fr,T('DAS BIST|DU!',470),W/2,900,puls(q,.035)*(1+.5*(1-weich(q/.18))))
        return blitz(fr,t,S_B,1,.3)
    if t<47.85:                                   # 8 Einreichen
        q=t-42.45; i=q*30; f=film('C',i); f=tipp(f,123,496,q-.45); f=tipp(f,88,579,q-4.75)
        fr=hinter(t); rein=weich(q/.5); gier=26*(1-rein)-8*math.sin(q*.6)+2
        fr=stelle(fr,handy(f),W/2,1235+900*(1-rein),.99*puls(t,.008),gier,4*math.sin(t*.6)); fr=verlauf(fr,.85,.2); z=VT['08']
        fr=wort(fr,'SCHICK UNS DEIN|BESTES REZEPT!',t,z+.02,z+2.0,285,175,ORANGE); fr=wort(fr,'UND ZEIG ALLEN,|WAS DU DRAUFHAST',t,z+2.05,47.85,285,170)
        return blitz(fr,t,42.45,.5)
    if t<55.35:                                   # 9 Community
        q=t-47.85; m=mosaik(); mh,mw=m.shape[:2]; z=2.9-1.62*sanft(q/7.2); cx=mw*(.5+.10*math.sin(q*.5)); cy=mh*(.52-.06*q/7)
        fr=cv2.warpAffine(m,np.float32([[z*.9,0,W/2-cx*z*.9],[0,z*.9,H/2-cy*z*.9]]),(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
        fr=glut(vig(dunkel(fr,.62),.75),t,1); z=VT['09']
        fr=wort(fr,'DEINE|REZEPTE.',t,z,z+1.55,900,380); fr=wort(fr,'DEIN|FEUER.',t,z+1.6,z+3.0,900,400,ORANGE)
        if t>=z+3.05:
            fr=drauf(fr,T('DEINE|GRILL-|COMMUNITY',360),W/2,900,puls(t,.03)*(1+.5*(1-weich((t-z-3.05)/.16))),0,min(1,(55.35-t)/.12))
        return blitz(blitz(fr,t,47.85,.6),t,z+3.05,.6)
    q=t-55.35                                     # 10 Schluss
    fr=vig(dunkel(kb('hero.jpg',min(1,q/6.5),1.05,1.25),.34),.85); fr=flammen(fr,t,1 if t>=S_E else .8,.95 if t>=S_E else .5); fr=glut(fr,t,1.3)
    if t<S_E:
        fr=drauf(fr,T('DIE|GRILLBIBEL',330),W/2,560,1+.4*(1-weich(q/.2)))
        fr=wort(fr,'DIEGRILLBIBEL.DE',t,55.55,S_E,1010,190,ORANGE); fr=wort(fr,'LINK IN DER BIO',t,57.85,S_E,1240,170)
    else:
        u=t-S_E; fr=drauf(fr,T('FEUER AN!',420),W/2,640,1+.6*(1-weich(u/.16))+.02*u)
        fr=wort(fr,'DIEGRILLBIBEL.DE',t,S_E+.25,99,980,190,ORANGE,art='hoch'); fr=wort(fr,'Link in der Bio',t,S_E+.35,99,1150,90,art='hoch')
        fr=blitz(fr,t,S_E,1,.35)
        if t>DAUER-.45: fr=dunkel(fr,max(0,(DAUER-t)/.45))
    return blitz(fr,t,55.35,.6)
def teil(a):
    i0,i1,ziel=a
    p=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r','30','-i','-','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-g','60',ziel+'.tmp.mp4'],stdin=subprocess.PIPE)
    for i in range(i0,i1): p.stdin.write(cv2.cvtColor(bild(i/FPS),cv2.COLOR_BGR2RGB).tobytes())
    p.stdin.close(); assert p.wait()==0; os.replace(ziel+'.tmp.mp4',ziel); return ziel
if __name__=='__main__':
    if sys.argv[1]=='probe':
        ts=[float(x) for x in sys.argv[2].split(',')]; n=int(sys.argv[3]); z=[cv2.resize(bild(t),(270,480),interpolation=cv2.INTER_AREA) for t in ts]
        z+=[np.zeros_like(z[0])]*(-len(z)%n); cv2.imwrite('/tmp/tr/probe.jpg',np.vstack([np.hstack(z[i:i+n]) for i in range(0,len(z),n)]))
    else:
        from concurrent.futures import ProcessPoolExecutor
        os.makedirs('/tmp/tr/seg',exist_ok=True); g=[0,212,425,638,768,900,1157,1274,1436,1661,int(DAUER*FPS)]
        nur=[int(x) for x in sys.argv[2].split(',')] if len(sys.argv)>2 else range(len(g)-1)
        with ProcessPoolExecutor(2) as ex: print(list(ex.map(teil,[(g[i],g[i+1],f'/tmp/tr/seg/{i:02d}.mp4') for i in nur])))
