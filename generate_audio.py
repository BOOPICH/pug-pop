import numpy as np
from scipy.signal import butter,sosfilt
from scipy.io.wavfile import write
from pathlib import Path
sr=48000; out=Path(__file__).resolve().parent/'public'/'audio'; out.mkdir(parents=True,exist_ok=True); rng=np.random.default_rng(921)
def env(t,a,d):return (1-np.exp(-t/a))*np.exp(-t/d)
def noise(t,lo,hi):return sosfilt(butter(2,[lo,hi],btype='bandpass',fs=sr,output='sos'),rng.normal(0,1,len(t)))
def chirp(t,f):return np.sin(2*np.pi*np.cumsum(f)/sr)
def save(n,x,peak=.65):
    x=x*np.minimum(1,np.arange(len(x))[::-1]/240); x=x/(max(abs(x))+1e-9)*peak
    delay=13; r=np.r_[np.zeros(delay),x[:-delay]]*.14+x*.86
    write(out/(n+'.wav'),sr,(np.clip(np.column_stack((x,r)),-1,1)*32767).astype(np.int16))
for i in range(6):
    t=np.arange(int(sr*.38))/sr; q=np.maximum(t-.035,0); f=(430+i*32)+620*np.exp(-q/.048)+75*np.sin(2*np.pi*31*q)*np.exp(-q/.09)
    rubber=(chirp(q,f)+.25*chirp(q,f*2.01)+.12*chirp(q,f*3.02))*env(q,.008,.065)*(t>.035)
    squish=noise(t,110,1100)*env(t,.008,.065)*1.0
    sticky=noise(q,1200,6500)*env(q,.002,.019)*(t>.035)*.34
    pop=chirp(q,150+120*np.exp(-q/.013))*env(q,.001,.026)*(t>.035)*.65
    save('squeeze'+str(i),rubber*.50+squish+sticky+pop,.68)
t=np.arange(int(sr*.23))/sr;save('release',noise(t,170,2200)*env(t,.002,.035)*.65+chirp(t,220+280*np.exp(-t/.021))*env(t,.002,.032)*.55,.25)
t=np.arange(int(sr*.65))/sr
x=np.zeros_like(t)
for delay,f in [(0,523.25),(.07,659.25),(.15,783.99)]:
 q=np.maximum(t-delay,0);x+=(np.sin(2*np.pi*f*q)+.2*np.sin(2*np.pi*f*2*q))*env(q,.006,.12)*(t>=delay)
save('match',x,.33)
t=np.arange(int(sr*.35))/sr;save('miss',chirp(t,290+90*np.exp(-t/.07))*env(t,.009,.10)*.8+noise(t,150,700)*env(t,.005,.045)*.25,.19)
t=np.arange(int(sr*1.1))/sr;x=np.zeros_like(t)
for delay,f in [(0,523.25),(.1,659.25),(.2,783.99),(.32,1046.5)]:
 q=np.maximum(t-delay,0);x+=(np.sin(2*np.pi*f*q)+.16*np.sin(2*np.pi*f*2*q))*env(q,.008,.19)*(t>=delay)
save('finish',x,.32)
