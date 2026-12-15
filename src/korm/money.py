"""Деньги: BYN, Decimal, до копейки, округление ROUND_HALF_UP."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def money(value: str | int | Decimal) -> Decimal:
    """Сумма в BYN до 0.01. float запрещён: он теряет копейки."""
    if isinstance(value, float):
        raise TypeError("цены нельзя передавать как float — используйте строку или Decimal")
    if isinstance(value, bool):
        raise TypeError("цена не может быть bool")
    if isinstance(value, str):
        value = value.strip().replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        d = Decimal(value)
    except InvalidOperation as e:
        raise ValueError(f"не похоже на цену: {value!r}") from e
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def money_str(d: Decimal) -> str:
    """Строка для JSON: "196.00"."""
    return str(d.quantize(CENT, rounding=ROUND_HALF_UP))
