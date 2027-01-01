"""Ana Plan — günlük kapanıştan sonra, KÂĞIT ÜZERİNDE. Mesaj sadece ilk gün ve ağırlık değişince gider.

Durum: tracking/core_plan.json · günlük kayıt: tracking/core_plan.csv (hold = yarı BTC yarı ETH al-tut)
"""
import csv
import json
import logging

from telegram.constants import ParseMode

from core import ROOT, core_plan, data, settings

log = logging.getLogger(__name__)
STATE = ROOT / "tracking" / "core_plan.json"
LOG = ROOT / "tracking" / "core_plan.csv"
COINS, COST = ("BTC", "ETH"), 0.0015  # işlem tutarının %0.15'i: komisyon + kayma
FIELDS = ["day", "btc_w", "eth_w", "equity", "hold"]


async def run(bot, chat_id: int) -> None:
    st = json.loads(STATE.read_text()) if STATE.exists() else None
    closes, days = {}, {}
    for s in COINS:
        df = (await data.fetch_ohlcv(s, "1d", limit=300)).iloc[:-1]  # son mum açık → at
        closes[s], days[s] = df["Close"].tolist(), df.index.as_unit("s").asi8.tolist()
    day = int(days["BTC"][-1])
    if int(days["ETH"][-1]) != day:
        raise RuntimeError("BTC ve ETH günleri farklı")
    if st and st["day"] >= day:
        return  # bu gün zaten işlendi

    first = st is None
    if first:
        st = {"w": {s: 0.0 for s in COINS}, "equity": 1.0, "hold": 1.0}
    else:
        ret = {s: closes[s][-1] / st["close"][s] - 1 for s in COINS}
        st["equity"] *= 1 + sum(st["w"][s] * ret[s] for s in COINS) / len(COINS)
        st["hold"] *= 1 + sum(ret.values()) / len(COINS)
    cap, lines = float(settings.get("capital_usd")) * st["equity"] / len(COINS), []
    for s in COINS:
        old, new = st["w"][s], core_plan.next_weight(st["w"][s], core_plan.target_weight(closes[s]))
        if new != old or first:
            act = "🟢 AL" if new > old else "🔴 SAT" if new < old else "⏸ BEKLE, nakitte kal"
            lines.append(f"{act}: <b>{s}</b> · elde olacak <b>{cap * new:,.0f}$</b> (önce {cap * old:,.0f}$)")
        st["equity"] *= 1 - abs(new - old) * COST / len(COINS)
        st["w"][s] = new
    st["day"], st["close"] = day, {s: closes[s][-1] for s in COINS}

    new_file = not LOG.exists()
    with LOG.open("a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(FIELDS)
        w.writerow([day, *(round(st["w"][s], 3) for s in COINS), round(st["equity"], 5), round(st["hold"], 5)])
    STATE.write_text(json.dumps(st, indent=1) + "\n")
    if lines:
        await bot.send_message(chat_id, "🧭 <b>Ana Plan (kâğıt üzerinde, gerçek para değil)</b>\n" + "\n".join(lines)
                               + f"\nBaşlangıçtan beri: plan {100 * (st['equity'] - 1):+.1f}% · al-tut "
                               f"{100 * (st['hold'] - 1):+.1f}%\n<i>Yatırım tavsiyesi değildir.</i>",
                               parse_mode=ParseMode.HTML)
    log.info("ana plan: %s", st)
