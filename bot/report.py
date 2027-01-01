"""Tarama sonucunu Telegram'a gönderme: özet tablo + 10'arlı grafik albümleri."""
import asyncio
import html
import logging
import time
from datetime import datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, MenuButtonWebApp, WebAppInfo
from telegram.constants import ParseMode

from bot import market_map, monitor
from core import chart, db, scanner, settings, strategy, tracker

TZ = ZoneInfo("Europe/Istanbul")

log = logging.getLogger(__name__)
ICON = {"AL": "🟢", "SAT": "🔴", "BEKLE": "🟡"}
SEND_TIMEOUT = 120


def caption(rank: int | None, r: dict) -> str:
    f = chart.fmt_price
    head = f"{rank}. " if rank else ""
    lines = [
        f"{head}{ICON[r['signal']]} {r['symbol']} — {r['signal']} ({chart.side_label(r)}) — Skor {r['score']:.0f}",
        f"Giriş (güncel fiyat) {f(r['entry'])} | SL {f(r['sl'])}",
        f"TP1 {f(r['tp1'])} | TP2 {f(r['tp2'])} | R:R {r['rr']:.1f}" + (" ⚠️ R:R düşük" if r["rr_low"] else ""),
    ]
    oc = r.get("onchain", {})
    if oc.get("available"):
        lines.append(f"Netflow 24s {chart.fmt_usd(oc['netflow_24h'])} · balina: {len(oc['whales'])}")
    return "\n".join(lines)


async def send_charts(bot: Bot, chat_id: int, results: list[dict], ranks: list[int] | None = None) -> None:
    ranks = ranks or [None] * len(results)
    media = []
    for rank, r in zip(ranks, results):
        png = await asyncio.to_thread(chart.coin_chart, r)
        media.append(InputMediaPhoto(png, caption=caption(rank, r)))
    for i in range(0, len(media), 10):
        chunk = media[i: i + 10]
        if len(chunk) == 1:
            await bot.send_photo(chat_id, chunk[0].media, caption=chunk[0].caption, write_timeout=SEND_TIMEOUT)
        else:
            await bot.send_media_group(chat_id, chunk, write_timeout=SEND_TIMEOUT)


async def send_report(bot: Bot, chat_id: int, title: str = "Sinyal Özeti",
                      quiet: bool = False) -> None:
    """Sıra: işlem olayları (doldu/TP1/stop…) → özet → yeni adaylar → tablolar (sadece table_hours'ta).
    quiet: tarama ve kayıt yapılır, Telegram'a mesaj gitmez."""
    cfg = settings.all_settings()
    await set_calc_menu(bot, chat_id, cfg)
    try:
        pos = await monitor.check(bot, chat_id, cfg, quiet=quiet)
    except Exception:  # noqa: BLE001 — takip hatası raporu durdurmasın
        log.exception("pozisyon takibi hatası")
        pos = []
    active = [p for p in pos if p["state"] in monitor.ACTIVE]
    longs, shorts, failed = await scanner.scan()
    # kripto dışı piyasalar: hata olursa kripto raporunu bozmasın
    try:
        fixed, b_longs, b_shorts, t_failed = await scanner.scan_tradfi()
    except Exception as e:  # noqa: BLE001
        log.exception("altın/gümüş/BIST taraması hatası")
        fixed, b_longs, b_shorts, t_failed = [], [], [], [f"Altın/Gümüş/BIST ({e})"]

    everything = longs + shorts + fixed + b_longs + b_shorts
    try:
        regs = await scanner.regimes(fixed)
    except Exception:  # noqa: BLE001 — rejim bilinmiyorsa filtre uygulanmaz
        log.exception("rejim hesaplanamadı")
        regs = {}
    # kuralı geçen herkes gösterilir (seçim kullanıcıda); zaten takipte olan varlık tekrar önerilmez
    cands = strategy.select(everything, cfg, regs, active=active, enforce_limits=False)
    for c in cands:
        c["candidate"] = True
    tracker.record(everything, cfg["entry_mode"])
    if quiet:
        log.info("sessiz rapor: %d kayıt, %d aday", len(everything), len(cands))
        return

    await send_summary(bot, chat_id, cfg, regs, pos, cands, title)
    try:
        ranked = {"crypto_long": longs, "crypto_short": shorts, "bist_long": b_longs, "bist_short": b_shorts}
        await market_map.send_board(bot, chat_id, cfg, regs, scanner.LAST_ALL, fixed, ranked, cands, active,
                                    with_charts=tables_due(cfg))
    except Exception:  # noqa: BLE001 — pano hatası raporu durdurmasın
        log.exception("piyasa panosu hatası")
    if cands:
        # fırsatlar da piyasa piyasa: önce kripto, sonra BIST, sonra altın/gümüş
        order = [g for g, _ in market_map.GROUPS]
        cands = sorted(cands, key=lambda c: order.index(market_map.group_of(c)))
        await send_candidates(bot, chat_id, cands, cfg, regs)
    if failed or t_failed:
        log.warning("veri alınamadı: %s", failed + t_failed)

    if not (cfg["legacy_tables"] and tables_due(cfg)):
        return
    tables = [
        (longs, f"🟢 KRİPTO LONG — en güçlü {len(longs)} (skor yüksekten düşüğe)", f"{title} · Kripto LONG", "Coin"),
        (shorts, f"🔴 KRİPTO SHORT — en güçlü {len(shorts)} (skor düşükten yükseğe)", f"{title} · Kripto SHORT", "Coin"),
        (fixed, f"🥇 ALTIN · GÜMÜŞ · ENDEKS — sabit liste ({len(fixed)}): gram altın/gümüş ₺ ve $, altın ons, "
                "BIST 100, BIST 30", "Altın · Gümüş · Endeks", "Varlık"),
        (b_longs, f"🟢 BIST100 LONG — en güçlü {len(b_longs)} (skor yüksekten düşüğe)", "BIST100 · LONG", "Varlık"),
        (b_shorts, f"🔴 BIST100 SHORT — en güçlü {len(b_shorts)} (skor düşükten yükseğe)", "BIST100 · SHORT", "Varlık"),
    ]
    # tek tek gönder: albümde birden çok açıklama olunca Telegram sohbette hiçbirini göstermiyor
    for rows, note, table_title, label in tables:
        if not rows:
            continue
        png = await asyncio.to_thread(chart.summary_table, rows, f"Moon or Doom — {table_title}",
                                      cfg["margin_usd"], cfg["leverage"], label)
        await bot.send_photo(chat_id, png, caption=note, write_timeout=SEND_TIMEOUT)
    if failed or t_failed:
        await bot.send_message(chat_id, f"Veri alınamadı: {', '.join(failed + t_failed)}")

    actionable = [r for r in longs + shorts if r["signal"] != "BEKLE"]
    if cfg["charts"] and actionable:
        await send_charts(bot, chat_id, actionable)

    # raporlar arası SL/TP uyarıları için adayların planlarını sakla (yerel bot)
    db.kv_set("last_plans", [
        {k: r[k] for k in ("symbol", "signal", "side", "entry", "sl", "tp1", "tp2")} | {"hits": []}
        for r in cands
    ])


def tables_due(cfg: dict) -> bool:
    """Bilgi tabloları sadece table_hours'taki raporlarda (GitHub gecikmesine karşı rapor dilimine yuvarlanır)."""
    hour = datetime.now(TZ).hour
    past = [h for h in cfg["report_hours"] if h <= hour]
    slot = max(past) if past else max(cfg["report_hours"])
    return slot in cfg["table_hours"]


async def send_summary(bot: Bot, chat_id: int, cfg: dict, regs: dict, pos: list[dict], cands: list[dict],
                       title: str) -> None:
    now = int(time.time())
    esc = html.escape
    risk = monitor.usd(cfg["capital_usd"] * cfg["risk_pct"] / 100, False)
    lines = [f"📋 <b>{esc(title)} — {datetime.now(TZ):%d.%m %H:%M}</b>"]
    if regs:
        lines += [f"{REGIME_TEXT[regs[k]].format(name=name, mkt=mkt)}"
                  for k, name, mkt in (("crypto", "BTC", "kriptoda"), ("bist", "BIST100", "BIST hisselerinde")) if k in regs]
    active = [p for p in pos if p["state"] in monitor.ACTIVE]
    recent = [p for p in pos if p["state"] not in monitor.ACTIVE
              and max([ts for _, ts in p["events"]], default=0) >= now - 86400]
    lines.append(f"\n<b>📂 Takipteki işlemler: {len(active)} açık/bekleyen</b>"
                 + (f" (kuralımız en fazla {cfg['max_open']} — karar senin)" if len(active) > cfg["max_open"] else ""))
    shown = monitor.position_lines(active + recent, now, cfg)
    lines.append("\n\n".join(shown) if shown else "Şu an açık ya da bekleyen işlem yok.")
    if cands:
        lines.append(f"\n🎯 <b>Kurallara uyan {len(cands)} yeni işlem fırsatı var</b> — ayrıntılar bir sonraki mesajda.")
    else:
        lines.append("\n🎯 Kurallara uyan yeni işlem fırsatı yok. Acele etme: beklemek de bir karardır.")
    a = tracker.virtual_account(now, cfg["capital_usd"], cfg["risk_pct"], cfg["max_open"], cfg["max_same_dir_crypto"])
    if a["trades"]:
        lines.append(f"\n💼 Deneme hesabı ({monitor.usd(cfg['capital_usd'], False)} ile başladı): şu an "
                     f"{monitor.usd(a['equity'], False)} · {a['trades']} işlem kapandı · işlem başına ortalama "
                     f"{monitor.usd(a['expectancy'] * cfg['capital_usd'] * cfg['risk_pct'] / 100)}")
    else:
        lines.append(f"\n💼 Deneme hesabı: henüz kapanmış işlem yok (her işlemde en fazla {risk} risk).")
    if not tables_due(cfg):
        lines.append(f"<i>Önemli piyasaların grafikleri {' ve '.join(f'{h:02d}:00' for h in cfg['table_hours'])} "
                     "raporlarında gelir.</i>")
    await bot.send_message(chat_id, "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=calc_buttons(cfg, []))


def calc_link(cfg: dict, r: dict | None = None) -> str:
    """Hesaplayıcı adresi; aday verilirse seviyeleri önceden doldurur."""
    if not r:
        return cfg["calc_url"]
    limit = cfg["entry_mode"] == "limit" and r["entry"] != r["price"]
    params = {"side": r["side"], "sym": r.get("name") or r["symbol"], "lev": f"{cfg['leverage']:g}",
              "mode": "limit" if limit else "market", "hz": cfg["horizon_h"],
              **{k: f"{r[k]:.10g}" for k in ("entry", "sl", "tp1", "tp2")}}
    return f"{cfg['calc_url']}?{urlencode(params)}"


def calc_buttons(cfg: dict, cands: list[dict]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(f"🧮 Hesapla: {r.get('name') or r['symbol']} "
                                  f"({'LONG' if r['side'] == 'long' else 'SHORT'})",
                                  web_app=WebAppInfo(calc_link(cfg, r)))] for r in cands]
    return InlineKeyboardMarkup(rows or [[InlineKeyboardButton("🧮 Pozisyon hesaplayıcıyı aç",
                                                               web_app=WebAppInfo(calc_link(cfg)))]])


async def set_calc_menu(bot: Bot, chat_id: int, cfg: dict) -> None:
    """Sohbetin menü butonunu hesaplayıcıya bağlar (Telegram'da kalıcı; her çalışmada yenilemek zararsız)."""
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonWebApp(
            "🧮 Hesapla", WebAppInfo(calc_link(cfg))))
    except Exception:  # noqa: BLE001 — menü butonu olmadan da rapor gitsin
        log.exception("menü butonu ayarlanamadı")


REGIME_TEXT = {
    "up": "📈 {name} yükseliş trendinde → {mkt} sadece ALIŞ (long: fiyat yükselirse kazanır) öneriliyor",
    "down": "📉 {name} düşüş trendinde → {mkt} sadece SATIŞ (short: fiyat düşerse kazanır) öneriliyor",
    "neutral": "↔️ {name} yatay → {mkt} iki yön de öneriliyor",
}
MARKET_NAME = {"crypto": "Kripto", "tradfi": "Emtia/Endeks", "bist": "BIST hisse"}


def candidate_text(i: int, r: dict, cfg: dict) -> str:
    """Bir işlem fırsatının kopyalanabilir, adım adım açıklaması (HTML)."""
    f, esc = chart.fmt_price_tr, html.escape
    name, verb = monitor.side_words(r)
    long = r["side"] == "long"
    limit = cfg["entry_mode"] == "limit" and r["entry"] != r["price"]
    if limit:
        entry = (f"Emir: <code>{f(r['entry'])}</code> fiyatına {'ALIŞ' if long else 'SATIŞ'} limit emri koy "
                 f"(şu an {f(r['price'])}; fiyat {'düşüp' if long else 'yükselip'} buraya gelirse {verb}. "
                 f"12 saatte gelmezse emri iptal et)")
    else:
        entry = f"Emir: şimdiki fiyattan (<code>{f(r['entry'])}</code>) {'ALIŞ' if long else 'SATIŞ'} yap"
    return "\n".join([
        f"<b>{i}) {esc(r.get('name') or r['symbol'])} — {name}</b> · {MARKET_NAME.get(r.get('market'), 'Kripto')} · "
        f"sinyal gücü {r['score']:.0f}/100",
        esc(entry).replace("&lt;code&gt;", "<code>").replace("&lt;/code&gt;", "</code>"),
        f"🛑 Zarar-kes (stop): <code>{f(r['sl'])}</code> → buraya gelirse en fazla "
        f"{monitor.usd(r['risk_usd'], False)} zararla çıkarsın",
        f"🎯 Hedef 1: <code>{f(r['tp1'])}</code> → pozisyonun yarısını kapat (+{monitor.usd(r['tp1_usd'] / 2, False)}), "
        f"sonra stopu girişe taşı",
        f"🎯 Hedef 2: <code>{f(r['tp2'])}</code> → kalan yarıyı kapat (+{monitor.usd(r['tp2_usd'] / 2, False)})",
        f"📐 Büyüklük: {monitor.usd(r['position_usd'], False)} işlem ({cfg['leverage']:g}x kaldıraçla "
        f"{monitor.usd(r['margin_usd'], False)} teminat) · en fazla {cfg['horizon_h'] // 24} gün tutulur",
        f"⚖️ Kazanç/risk: {r['rr']:.1f} (1 $ riske karşı ilk hedefte {r['rr']:.1f} $)".replace(".", ","),
    ])


async def send_candidates(bot: Bot, chat_id: int, cands: list[dict], cfg: dict, regs: dict | None = None) -> None:
    """Kopyalanabilir metin (Telegram 4096 karakter sınırına göre bölünür); son parçanın altında hesaplama butonları.
    Tablo görünümü piyasa panosunda (yeşil satırlar)."""
    head = (f"🎯 <b>İŞLEM FIRSATLARI ({len(cands)})</b> — panodaki yeşil satırların ayrıntısı. Hepsi kurallara uyuyor, "
            f"hangisine gireceğine sen karar ver (önerimiz aynı anda en fazla {cfg['max_open']} işlem).\n"
            "Rakamların üstüne dokununca kopyalanır.")
    chunks, cur = [], head
    labels = dict(market_map.GROUPS)
    prev = None
    for i, r in enumerate(cands, 1):
        block = candidate_text(i, r, cfg)
        grp = market_map.group_of(r)
        if grp != prev:
            block = f"<b>— {labels[grp]} —</b>\n" + block
            prev = grp
        if len(cur) + len(block) + 2 > 3800:
            chunks.append(cur)
            cur = block
        else:
            cur += "\n\n" + block
    chunks.append(cur)
    for i, c in enumerate(chunks):
        last = i == len(chunks) - 1
        await bot.send_message(chat_id, c, parse_mode=ParseMode.HTML,
                               reply_markup=calc_buttons(cfg, cands) if last else None)


async def send_result(bot: Bot, chat_id: int, period: str) -> None:
    """period: daily/weekly/monthly/3m/6m/9m/12m isabet grafiği; özet tracking/results.csv'ye kaydedilir."""
    since, until, title = tracker.period_bounds(period)
    summary = await tracker.evaluate(since, until)
    o = summary["overall"]
    if not o["total"]:
        await bot.send_message(chat_id, f"📊 {title}: bu dönemde kayıtlı tahmin yok.")
        return
    tracker.save_result(period, title, summary)
    png = await asyncio.to_thread(chart.result_chart, summary, title)
    acc = "—" if o["accuracy"] is None else f"%{o['accuracy']:.0f}"
    a = summary["account"]
    exp = "—" if a["expectancy"] is None else f"{a['expectancy']:+.2f} R"
    note = (f"📊 {title}\n{o['total']} tahmin → ✓ {o['tp']} hedef, ✗ {o['sl']} stop, "
            f"○ {o['open']} açık. Doğruluk {acc}\n"
            f"💼 Sanal hesap (başlangıçtan beri): {a['equity']:,.0f} $ · {a['trades']} işlem · beklenti {exp} · "
            f"en büyük düşüş %{a['max_dd']:.1f}".replace(",", "."))
    for m, label in (("crypto", "₿ Kripto"), ("bist", "🏛 BIST hisse"), ("tradfi", "🥇 Altın/Gümüş/Endeks")):
        s = summary["by_market"].get(m)
        if s and s["total"]:
            acc_m = "—" if s["accuracy"] is None else f"%{s['accuracy']:.0f}"
            note += f"\n{label}: {s['total']} tahmin · ✓ {s['tp']} ✗ {s['sl']} · doğruluk {acc_m}"
    await bot.send_photo(chat_id, png, caption=note, write_timeout=SEND_TIMEOUT)
