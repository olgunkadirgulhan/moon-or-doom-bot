import asyncio

from bot import monitor, report


class Bot:
    def __init__(self):
        self.sent = 0

    async def send_message(self, *a, **k):
        self.sent += 1

    send_photo = send_media_group = send_message


def test_quiet_report_records_but_sends_nothing(monkeypatch):
    saved, bot = [], Bot()

    async def nothing(*a, **k):
        return None

    async def one_event(*a, **k):
        return [{"ts": 1, "market": "crypto", "symbol": "X", "side": "long", "state": "SL", "events": [("SL", 2)]}]

    async def scan():
        return [], [], []

    async def scan_tradfi():
        return [], [], [], []

    async def regimes(_):
        return {}

    monkeypatch.setattr(report, "set_calc_menu", nothing)
    monkeypatch.setattr(monitor, "positions", one_event)
    monkeypatch.setattr(monitor, "_event_msg", lambda *a: "olay")
    monkeypatch.setattr(monitor, "_save_state", lambda s: None)
    monkeypatch.setattr(report.scanner, "scan", scan)
    monkeypatch.setattr(report.scanner, "scan_tradfi", scan_tradfi)
    monkeypatch.setattr(report.scanner, "regimes", regimes)
    monkeypatch.setattr(report.tracker, "record", lambda *a: saved.append(1))
    asyncio.run(report.send_report(bot, 1, quiet=True))
    assert bot.sent == 0 and saved == [1]
