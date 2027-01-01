from core.core_plan import next_weight, target_weight


def test_down_is_cash_up_is_invested():
    assert target_weight([300 - i for i in range(200)]) == 0
    assert target_weight([100 + i for i in range(200)]) == 1


def test_small_change_ignored_but_exit_always():
    assert next_weight(0.50, 0.55) == 0.50
    assert next_weight(0.50, 0.70) == 0.70
    assert next_weight(0.05, 0.0) == 0.0
