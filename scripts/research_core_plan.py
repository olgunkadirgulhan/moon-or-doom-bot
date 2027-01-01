import json,sys,os,math,datetime as dt
# Sinyal: gun kapanisi. Islem: ertesi gun acilisi. Getiri: acilis->acilis. Geleceğe bakma yok.
d=sys.argv[1];COST=float(sys.argv[2]) if len(sys.argv)>2 else .0015
K={f[:-5]:json.load(open(d+'/'+f)) for f in os.listdir(d) if f.endswith('.json')}
K={s:k for s,k in K.items() if len(k)>400}
def pos(k,rule):
    c=[x[2] for x in k];P=[]
    for i in range(len(c)):
        if i<200: P.append(None);continue
        if rule=='tut': P.append(1.);continue
        if rule=='sma200': P.append(1. if c[i]>sum(c[i-199:i+1])/200 else 0.);continue
        v=[1 if c[i]>c[i-n] else 0 for n in(30,90,180)];f=sum(v)/3
        if rule=='mom': P.append(f);continue
        r=[math.log(c[j]/c[j-1]) for j in range(i-29,i+1)];m=sum(r)/30
        vol=math.sqrt(sum((x-m)**2 for x in r)/29*365)
        w=min(1,.4/max(vol,1e-9))
        P.append((2*f-1)*w if rule=='mom_ls' else f*w)
    return P
def rets(k,rule):
    P=pos(k,rule);R={};old=0;T=0
    for i in range(200,len(k)-2):
        p=P[i]
        if abs(p-old)<.1 and not(p==0 and old): p=old   # kucuk degisimde islem yok
        g=k[i+2][1]/k[i+1][1]-1
        R[k[i+1][0]]=p*g-abs(p-old)*COST-(max(-p,0)*.05/365);T+=abs(p-old);old=p
    return R
def port(ss,rule):
    A=[rets(K[s],rule) for s in ss];days=sorted(set().union(*A))
    return {t:sum(a[t] for a in A if t in a)/sum(t in a for a in A) for t in days}
def stat(R,a,b):
    x=[r for t,r in sorted(R.items()) if a<=dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).strftime('%F')<b]
    if len(x)<20:return '   yok'
    e=p=1;D=0
    for r in x:e*=1+r;p=max(p,e);D=max(D,1-e/p)
    m=sum(x)/len(x);s=math.sqrt(sum((r-m)**2 for r in x)/len(x)) or 1
    return f"yil%{100*(e**(365/len(x))-1):+5.0f} dus%{100*D:3.0f} Sh{m/s*365**.5:+.2f}"
print({s:(len(k),dt.datetime.fromtimestamp(k[-1][0]/1000,dt.timezone.utc).strftime('%F')) for s,k in K.items()})
U=[('BTC',['BTC']),('BTC+ETH',['BTC','ETH']),('SEPET',list(K))]
for n,ss in U:
    for rule in('tut','sma200','mom','mom_vol','mom_ls'):
        R=port(ss,rule)
        print(f"{n:8}{rule:8}| EGITIM<2023 {stat(R,'2018','2023')} | TEST2023+ {stat(R,'2023','2030')} | son1yil {stat(R,'2026-01-02','2030')}")
print('YILLIK')
for n,ss in U:
    for rule in('tut','mom','mom_vol','mom_ls'):
        R=port(ss,rule);print(n,rule,' '.join(f"{y}:{stat(R,str(y),str(y+1)).split(' dus')[0][3:]}" for y in range(2018,2027)))
