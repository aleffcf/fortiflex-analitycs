import calendar
from datetime import date
from decimal import Decimal, InvalidOperation


def period_for_month(month_value: str, today: date | None = None) -> tuple[date, date]:
    """Return the requested calendar month, capped at today for the current month."""
    try:
        year, month = (int(part) for part in month_value.split("-", maxsplit=1))
        start = date(year, month, 1)
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("Mês inválido; use o formato AAAA-MM.") from exc

    today = today or date.today()
    current_month = date(today.year, today.month, 1)
    if start > current_month:
        raise ValueError("Não é possível consultar um mês futuro.")

    if start == current_month:
        return start, today

    last_day = calendar.monthrange(year, month)[1]
    return start, date(year, month, last_day)


def aggregate_entitlements(entitlements: list[dict]) -> dict[str, Decimal]:
    """Sum points per serial number without using binary floating-point math."""
    totals: dict[str, Decimal] = {}
    for entitlement in entitlements:
        serial = entitlement.get("serialNumber")
        if not serial:
            raise ValueError("A resposta da FortiFlex contém um asset sem serialNumber.")
        try:
            points = Decimal(str(entitlement["points"]))
        except (KeyError, InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Pontos inválidos para o asset {serial}.") from exc
        totals[serial] = totals.get(serial, Decimal("0")) + points
    return totals
