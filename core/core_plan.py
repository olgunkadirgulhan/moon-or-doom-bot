"""Ana Plan kuralı (BTC + ETH, sadece al/nakit) — saf hesap, ağ yok. Backtest: tracking/research_core_plan.md"""
import math

LOOKBACKS, VOL_DAYS, TARGET_VOL, MIN_CHANGE = (30, 90, 180), 30, 0.40, 0.10


def target_weight(closes) -> float:
    """0..1: 30/90/180 gün önceye göre yükselişte olanların oranı × min(1, %40 / yıllık oynaklık)."""
    c = [float(x) for x in closes]
    if len(c) <= max(LOOKBACKS):
        raise ValueError("yetersiz günlük veri")
    up = sum(c[-1] > c[-1 - n] for n in LOOKBACKS) / len(LOOKBACKS)
    r = [math.log(c[i] / c[i - 1]) for i in range(len(c) - VOL_DAYS, len(c))]
    m = sum(r) / len(r)
    vol = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1) * 365)
    return up * min(1.0, TARGET_VOL / max(vol, 1e-9))


def next_weight(old: float, target: float) -> float:
    """Küçük değişimde işlem yapma; tamamen çıkış her zaman uygulanır."""
    if target == 0:
        return 0.0
    return target if abs(target - old) >= MIN_CHANGE else old
