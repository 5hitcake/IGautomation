import numpy as np,subprocess
SR=48000;D=61.9;N=int(D*SR);T='/home/claude/igautomation/trailer_ton/'
def lade(f,ch=1,af='anull'):
    a=np.frombuffer(subprocess.run(['ffmpeg','-loglevel','error','-i',f,'-af',af,'-ac',str(ch),'-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout,np.float32);return a.reshape(-1,ch)
VT={'01':.7,'02':4.0,'03':7.3,'04':15.5,'05':25.9,'06':30.6,'07':38.15,'08':42.6,'09':48.0,'10':55.5}
st=np.zeros((N+SR*3,1),np.float32)
for k,t in VT.items():
    v=lade(T+f'v{k}.wav',1,'highpass=f=70,equalizer=f=130:t=q:w=1:g=2.5,equalizer=f=3500:t=q:w=1.2:g=2.5,acompressor=threshold=-20dB:ratio=3:attack=8:release=120')
    lauf=np.sqrt(np.mean(v[np.abs(v)>.02]**2)); v=v*(.17/lauf); i=int(t*SR); st[i:i+len(v)]+=v
st=st[:N]
m=lade(T+'song1.mp3',2)[:N]; m=np.vstack([m,np.zeros((N-len(m),2),np.float32)])
# Musik macht dem Sprecher Platz
e=np.abs(st[:,0]);b=480;en=np.sqrt((e[:N//b*b].reshape(-1,b)**2).mean(1));an=(en>.012).astype(np.float32)
g=np.zeros_like(an);x=0
for i,a in enumerate(an):
    z=a if a>x else max(a,x-.022); x=x+(z-x)*(.35 if z>x else 1); g[i]=x
duck=np.interp(np.arange(N),np.arange(len(g))*b,1-.60*g)[:,None]
mix=m*.80*duck+st*1.0
rng=np.random.default_rng(1)
def dazu(t,s,l=1): 
    i=int(t*SR); s=s[:max(0,N-i)]; mix[i:i+len(s)]+=(s*l)[:,None]
def bumm(d=1.3,f0=95,f1=34):
    n=int(d*SR);z=np.arange(n)/SR;f=f1+(f0-f1)*np.exp(-z*9);return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-z*3.4)
def wusch(d=.45):
    n=int(d*SR);r=rng.normal(size=n);F=np.fft.rfft(r);fr=np.fft.rfftfreq(n,1/SR);F*=np.exp(-((np.log2(np.maximum(fr,1)/1400))**2)/1.6);r=np.fft.irfft(F,n);r/=np.abs(r).max();z=np.linspace(0,1,n);return r*np.sin(np.pi*z**1.8)**2
def feuer(d):
    n=int(d*SR);r=np.cumsum(rng.normal(size=n));r-=np.convolve(r,np.ones(2400)/2400,'same');r/=np.abs(r).max()+1e-9
    for _ in range(int(d*11)):
        i=rng.integers(0,n-900);r[i:i+800]+=rng.normal(size=800)*np.exp(-np.arange(800)/rng.uniform(40,160))*rng.uniform(.3,1)
    z=np.ones(n);k=int(.3*SR);z[:k]=np.linspace(0,1,k);z[-k:]=np.linspace(1,0,k);return r*z
dazu(0,feuer(5.4),.13);dazu(38.5,feuer(1.9),.14);dazu(40.4,feuer(2),.10);dazu(59.9,feuer(2),.14)
for t in (5.4545,40.40,60.0): dazu(t,bumm(),.55)
for t in (.72,1.25,1.85): dazu(t,bumm(.6),.32)
for t in (7.05,18.2,21.25,25.6,30.0,42.45,47.85,55.35): dazu(t-.3,wusch(),.20)
for t in (23.64,24.13,24.62,25.11,31.09,32.18,32.73,33.82,34.91,36.0,37.09): dazu(t-.16,wusch(.25),.13)
mix[-int(.35*SR):]*=np.linspace(1,0,int(.35*SR))[:,None]
mix=np.tanh(mix*1.15)/1.0; p=subprocess.run(['ffmpeg','-loglevel','error','-y','-f','f32le','-ar',str(SR),'-ac','2','-i','-','-af','loudnorm=I=-14:TP=-1.2:LRA=9','-ar','48000','/tmp/tr/ton.wav'],input=mix.astype(np.float32).tobytes());
i=lambda a,b:round(float(20*np.log10(np.sqrt((a[int(b[0]*SR):int(b[1]*SR)]**2).mean())+1e-9)),1)
for s in ((7.4,10),(18.6,24),(31,37),(48,51)): print(s,'Stimme',i(st,s),'Musik',i(m*.8*duck,s))
