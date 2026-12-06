---
name: money-test
description: How to write a test for anything involving money in NovaPay - exact amounts in whole cents, a real cart from the menu, red before the fix, green after. Use when a ticket mentions prices, totals, fees, refunds, payouts or "a cent off".
---

# Testing money the NovaPay way

## The rule, in one story

Computers store most decimal numbers almost, not exactly. Ask Python for `4.85 + 3.55 + 2.19` and it does not get
10.59: it gets something like `10.589999999999998`. If the code then does `int(total * 100)`, `int` simply cuts off
everything after the point, and you get **1058** cents. One cent gone, on one coffee order. On a million orders,
$10,000.

So at NovaPay **every amount is a whole number of cents**: `1059` means $10.59. Text prices like `"4.85"` are turned
into cents **once**, at the edge, and from then on we only add and multiply whole numbers.

Safe ways to turn `"4.85"` into 485:
```python
from decimal import Decimal
cents = int(Decimal("4.85") * 100)          # Decimal keeps "4.85" exact
# or, without Decimal:
dollars, _, rest = "4.85".partition(".")
cents = int(dollars) * 100 + int((rest + "00")[:2])
```
Never `float("4.85")`, never `int(price * 100)` on a float, never `round()` to "fix" it.

## The steps

1. **Say what "correct" means in one line**, in cents. Example: "the cart latte + muffin + cookie totals 1059 cents".
2. **Use a real cart** from the menu (`GET /api/menu`, or `MENU` in `app/api/novapay_api.py`). Use the real item ids
   (`oat-latte`, `blueberry-muffin`, `choc-cookie`, `espresso`...).
   NovaPay's classic bug cart: Oat Milk Latte $4.85 + Blueberry Muffin $3.55 + Chocolate Chip Cookie $2.19 = $10.59.
3. **Read the existing tests first** in `app/tests/test_payments.py` and reuse its `buy(*item_ids)` helper: it
   buys one of each item with a fresh NovaPay that keeps its data in memory (no AWS). Do not invent a new way to
   start the app.
4. **Write the smallest test** that checks exactly your one line. Compare whole numbers with `==`:
   ```python
   def test_cart_total_is_exact_in_cents():
       # Bean & Bloom reported: receipt $10.59, dashboard $10.58
       _, payment, receipt = buy("oat-latte", "blueberry-muffin", "choc-cookie")
       assert payment["amount_cents"] == 1059
   ```
5. **Check every place the amount appears**: the payment's `amount_cents`, the fee (2.9% + 30 cents, in whole cents),
   the net, the dashboard summary, and the receipt's `amount_display` (`"$10.59"`). The bug hides where two of them
   disagree.
6. **Run it and show it red**: `python3 -m pytest app/tests -k cents -q`. Explain in one sentence why it fails.
7. **After the fix, run everything**: `python3 -m pytest app/tests -q`. All green.
8. **Check the live app like a customer** after `novapay deploy`: same cart, receipt and dashboard agree.

## Good test names

`test_cart_total_is_exact_in_cents`, `test_fee_is_rounded_in_whole_cents`, `test_refund_never_exceeds_payment`.
A teammate should understand the bug from the name alone.

## Never
- Never compare money with a tolerance (`abs(a - b) < 0.01`): a cent off IS the bug.
- Never change a test's expected number to make it pass.

## If pytest is missing
`python3 -m pytest` says "No module named pytest": install it once with `pip install --user pytest`
(or `uv pip install pytest` if the computer uses uv), then run the tests again.
