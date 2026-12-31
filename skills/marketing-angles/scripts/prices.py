"""Check annual vs twelve monthly totals without turning a price into a promotion."""

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
import re


def amount(value):
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,4})?", value):
        raise argparse.ArgumentTypeError(
            "Use a nonnegative amount like 299.95, without a currency symbol."
        )
    return Decimal(value)


def compare(monthly, annual, *, same_scope=False, same_tax=False, all_fees=False):
    checks = {"same_scope": same_scope, "same_tax": same_tax, "all_fees": all_fees}
    missing = [name for name, verified in checks.items() if not verified]
    if missing:
        return {"status": "hold", "missing": missing}
    base = monthly * 12
    delta = base - annual
    result = {
        "monthly_total": str(base),
        "annual_upfront": str(annual),
        "difference": str(abs(delta)),
        "status": "saving" if delta > 0 else "premium" if delta < 0 else "equal",
        "percent": None,
    }
    if base > 0:
        pct = abs(delta) * 100 / base
        rounded = pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        # Avoid turning a tiny real change into 0% or a tiny remaining cost into 100%.
        if rounded == pct or rounded not in (0, 100):
            result["percent"] = str(rounded)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("monthly", type=amount, help="One comparable monthly payment")
    parser.add_argument(
        "annual", type=amount, help="One upfront price for twelve months"
    )
    parser.add_argument(
        "--same-scope",
        action="store_true",
        help="Same service, quantity, region, currency, duration and comparable terms confirmed",
    )
    parser.add_argument(
        "--same-tax",
        action="store_true",
        help="Taxes included and comparable for both prices",
    )
    parser.add_argument(
        "--all-fees",
        action="store_true",
        help="All mandatory fees included, with no omitted one-off charges",
    )
    print(json.dumps(compare(**vars(parser.parse_args()))))


if __name__ == "__main__":
    main()
