"""Strict boundary conversion for existing Float models, pending FXP-010/011."""
from decimal import Decimal, DecimalException, localcontext
import math

EXPONENTS = {"NGN": 2, "USD": 2, "GBP": 2, "EUR": 2, "CAD": 2, "INR": 2}


def minor_units(value, currency):
    if currency not in EXPONENTS or isinstance(value, bool):
        raise ValueError("Unsupported currency or amount")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or not math.isfinite(float(amount)):
            raise ValueError("Amount needs review")
        with localcontext() as context:
            context.prec = max(28, len(amount.as_tuple().digits) + EXPONENTS[currency] + 2)
            scaled = amount.scaleb(EXPONENTS[currency])
            if scaled != scaled.to_integral_value():
                raise ValueError("Amount needs review")
        result = int(scaled)
        if result > 9_000_000_000_000_000:
            raise ValueError('Amount exceeds supported bounds')
        return result
    except (DecimalException, TypeError, OverflowError):
        raise ValueError("Amount needs review") from None


def major_units(value, currency):
    with localcontext() as context:
        context.prec = max(28, len(str(abs(value))) + 2)
        return Decimal(value).scaleb(-EXPONENTS[currency])
