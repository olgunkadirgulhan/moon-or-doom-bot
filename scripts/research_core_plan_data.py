import json,urllib.request,time,sys
out=sys.argv[1]
for s in "BTC ETH BNB XRP ADA LTC TRX LINK DOGE SOL AVAX EOS XLM NEO ETC DASH".split():
    a=[];t=1500000000000
    while 1:
        try:k=json.load(urllib.request.urlopen(f"https://data-api.binance.vision/api/v3/klines?symbol={s}USDT&interval=1d&limit=1000&startTime={t}",timeout=20))
        except Exception as e: print(s,e);break
        a+=k
        if len(k)<1000:break
        t=k[-1][0]+1;time.sleep(.2)
    json.dump([[x[0],float(x[1]),float(x[4])] for x in a],open(f"{out}/{s}.json","w"));print(s,len(a),end=' ')
