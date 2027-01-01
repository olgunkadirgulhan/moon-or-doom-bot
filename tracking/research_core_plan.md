# Ana Plan araştırması (02.01.2027)

Günlük mum, sinyal kapanışta, işlem ertesi açılışta, maliyet işlem tutarının %0.15'i. Kurallar baştan sabitlendi (5 kural × 3 evren).
Eğitim 2018–2022, test 2023 → 01.01.2027. Seçim ölçütü: eğitim Sharpe.

| BTC+ETH (yarı yarıya) | Eğitim: yıllık / düşüş / Sharpe | Test: yıllık / düşüş / Sharpe | Son 1 yıl |
|---|---|---|---|
| al-tut | +%12 / %83 / 0.55 | +%21 / %68 / 0.62 | −%45 |
| SMA200 | +%31 / %62 / 0.79 | +%27 / %30 / 0.82 | −%2 |
| 30/90/180g momentum | +%38 / %56 / 0.89 | +%22 / %31 / 0.75 | −%14 |
| **momentum + oynaklık hedefi %40 (seçilen)** | +%28 / %34 / 1.06 | +%19 / %28 / 0.80 | −%14 |
| aynısı, al/sat (short) | +%32 / %39 / 1.06 | +%11 / %28 / 0.50 | +%11 |

- Maliyet iki katına çıkınca seçilen kural testte +%17 / %29 / 0.72.
- 16 coinlik sepet testte daha zayıf: +%12 / %26 / 0.67 → altcoin eklenmedi.
- Short: eğitimde eşit, testte zayıf; tasfiye ve fonlama riski ekler → eklenmedi.
- Dürüst okuma: kural al-tuttan daha çok kazandırmıyor, düşüşü yarıdan fazla azaltıyor. 2018, 2022 ve 2026 zararla kapandı.
- Canlı: kâğıt üzerinde, tracking/core_plan.csv.

Tekrar: `python scripts/research_core_plan_data.py KLASOR && python scripts/research_core_plan.py KLASOR [maliyet]`
