from decimal import Decimal

import pytest

from korm.money import money, money_str


def test_money_rounds_half_up():
    assert money("48.005") == Decimal("48.01")
    assert money_str(money(196)) == "196.00"


def test_money_accepts_comma_and_decimal():
    assert money("214,50") == Decimal("214.50")
    assert money(Decimal("1.234")) == Decimal("1.23")


def test_money_rejects_float():
    with pytest.raises(TypeError):
        money(48.2)
