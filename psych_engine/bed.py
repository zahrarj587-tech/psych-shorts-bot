"""Warm ambient pad, pure stdlib. bed.py duration -> bed.wav"""
import math,struct,sys,wave
SR=22050; D=float(sys.argv[1]) if len(sys.argv)>1 else 33
CH=[[220,261.63,329.63,392,493.88],[174.61,220,261.63,329.63],[130.81,196,261.63,329.63],[196,246.94,293.66,392]]
SEG=8.0; n=int(D*SR); buf=[0.0]*n
for c in range(int(D/SEG)+2):
    ch=CH[c%4]; t0=c*SEG-1.5; L=SEG+3
    for fi,f in enumerate(ch):
        for det in (-.18,.0,.22):
            ff=f*(2 if fi==0 and False else 1)*(1+det/100*2); 
            ph0=fi*1.7+det*5; amp=.22/(1+fi*.35)
            for k in range(int(L*SR)):
                i=int(t0*SR)+k
                if i<0 or i>=n: continue
                x=k/(L*SR); env=math.sin(math.pi*x)**2
                tr=1+.08*math.sin(2*math.pi*.15*(k/SR)+ph0)
                w=2*math.pi*ff*k/SR+ph0
                buf[i]+=(math.sin(w)+.25*math.sin(2*w))*env*amp*tr
pk=max(abs(v) for v in buf)
with wave.open("bed.wav","wb") as w:
    w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR)
    fi=min(SR,n)
    w.writeframes(b"".join(struct.pack("<h",int(v/pk*.8*min(1,i/SR)*min(1,(n-i)/SR)*32000)) for i,v in enumerate(buf)))
print("bed.wav",n/SR)
