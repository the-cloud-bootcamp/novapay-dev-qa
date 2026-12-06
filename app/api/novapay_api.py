"""NovaPay API: the one function behind https://<app>/api/*.

Kept small on purpose: no framework, a tiny router, four DynamoDB tables.
Rule of the house: every amount of money is a whole number of cents (1059 = $10.59).

Runs in AWS Lambda (behind API Gateway HTTP API), or locally with an in-memory
store (`novapay dev`, see dev_server.py) when NOVAPAY_STORE=memory.
"""
import base64
import json
import os
import random
import secrets
import time
from datetime import datetime, timedelta, timezone

import store as store_mod

VERSION = "1.0.0"
MERCHANT = {
    "id": "bean-and-bloom",
    "name": "Bean & Bloom Coffee",
    "city": "Austin, TX",
    "bank": "Chase ****6789",
}

# The menu. Prices are what the customer sees, in dollars.
MENU = [
    {"id": "oat-latte", "name": "Oat Milk Latte", "price": "4.85", "emoji": "☕",
     "description": "Double shot, steamed oat milk", "popular": True},
    {"id": "blueberry-muffin", "name": "Blueberry Muffin", "price": "3.55", "emoji": "🧁",
     "description": "Baked every morning", "popular": True},
    {"id": "choc-cookie", "name": "Chocolate Chip Cookie", "price": "2.19", "emoji": "🍪",
     "description": "Brown butter, sea salt", "popular": True},
    {"id": "espresso", "name": "Espresso", "price": "3.00", "emoji": "☕",
     "description": "Single origin, Guatemala", "popular": False},
    {"id": "cold-brew", "name": "Cold Brew", "price": "4.50", "emoji": "🧊",
     "description": "Steeped 18 hours", "popular": False},
    {"id": "chai", "name": "Chai Latte", "price": "4.25", "emoji": "🍵",
     "description": "House spice blend", "popular": False},
    {"id": "avocado-toast", "name": "Avocado Toast", "price": "8.00", "emoji": "🥑",
     "description": "Sourdough, chili flakes", "popular": False},
    {"id": "croissant", "name": "Butter Croissant", "price": "3.75", "emoji": "🥐",
     "description": "Laminated in house", "popular": False},
]
MENU_BY_ID = {m["id"]: m for m in MENU}
TEST_CARD = "4242424242424242"
PAYOUT_TZ_NAME = "America/Chicago"


# --------------------------------------------------------------------------- money
def fee_cents(amount_cents):
    """NovaPay's fee: 2.9% + 30 cents, in whole cents, rounded half up."""
    return (amount_cents * 29 + 500) // 1000 + 30


def cents_to_display(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"


def cart_total(cart):
    """Adds up the cart. Returns the total in dollars."""
    total = 0.0
    for line in cart:
        total += float(line["price"]) * line["qty"]
    return total


# --------------------------------------------------------------------------- helpers
def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_id(prefix):
    return f"{prefix}_{secrets.token_urlsafe(9).replace('-', 'x').replace('_', 'y')}"


def _central_offset(dt):
    """US Central time offset (CST -6 / CDT -5), enough for display and payout dates."""
    y = dt.year
    # second Sunday of March, first Sunday of November, at 08:00 UTC
    march = datetime(y, 3, 8, 8, tzinfo=timezone.utc)
    start = march + timedelta(days=(6 - march.weekday()) % 7)
    nov = datetime(y, 11, 1, 7, tzinfo=timezone.utc)
    end = nov + timedelta(days=(6 - nov.weekday()) % 7)
    return timedelta(hours=-5) if start <= dt < end else timedelta(hours=-6)


def central_date(dt):
    return (dt + _central_offset(dt)).date().isoformat()


def _resp(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body),
    }


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# --------------------------------------------------------------------------- the app
class NovaPay:
    def __init__(self, store=None):
        self.store = store or store_mod.from_env()

    # ---- payments
    def create_payment(self, body, source="customer"):
        items = body.get("items") or []
        if not isinstance(items, list) or not items:
            raise ApiError(400, "empty_cart", "Add at least one item to the cart.")
        cart = []
        for it in items:
            m = MENU_BY_ID.get(str(it.get("id")))
            qty = int(it.get("qty", 1) or 1)
            if not m or qty < 1 or qty > 20:
                raise ApiError(400, "bad_item", f"Unknown item or quantity: {it.get('id')}")
            cart.append({"id": m["id"], "name": m["name"], "qty": qty, "price": m["price"]})
        # Lines are added in menu order, like the old register did.
        order = {m["id"]: i for i, m in enumerate(MENU)}
        cart.sort(key=lambda l: order[l["id"]])

        card = str(body.get("card_number", "")).replace(" ", "")
        if card != TEST_CARD:
            raise ApiError(402, "card_declined",
                           "Card declined. Use the test card 4242 4242 4242 4242 (no real money moves).")

        price = cart_total(cart)
        amount_cents = int(price * 100)
        fee = fee_cents(amount_cents)
        now = _now()
        pid = _new_id("pay")
        rid = "rcpt_" + pid[4:]
        payment = {
            "id": pid, "merchant_id": MERCHANT["id"], "created_at": _iso(now),
            "items": cart, "amount_cents": amount_cents, "fee_cents": fee,
            "net_cents": amount_cents - fee, "currency": "usd", "status": "succeeded",
            "refunded_cents": 0, "card_last4": card[-4:], "source": source,
            "receipt_id": rid, "receipt_url": self.store.receipt_url(rid),
            "amount_display": f"${price:.2f}",
        }
        receipt = {
            "id": rid, "payment_id": pid, "merchant": MERCHANT["name"], "created_at": payment["created_at"],
            "items": cart, "amount_display": f"${price:.2f}", "card_last4": card[-4:],
            "receipt_url": payment["receipt_url"],
        }
        self.store.put("payments", payment)
        self.store.put("ledger", {"id": _new_id("led"), "created_at": payment["created_at"],
                                  "type": "payment", "payment_id": pid,
                                  "amount_cents": amount_cents, "fee_cents": fee})
        self.store.put_receipt(rid, render_receipt_html(receipt))
        self.store.emit("PaymentCreated", {"payment_id": pid, "amount_cents": amount_cents,
                                           "source": source})
        return payment, receipt

    def list_payments(self, limit=50):
        payments = self.store.recent("payments", days=8)
        payments.sort(key=lambda p: p["created_at"], reverse=True)
        return payments[:limit], self.summary(payments)

    def summary(self, payments):
        now = _now()
        today = central_date(now)
        days = [central_date(now - timedelta(days=i)) for i in range(6, -1, -1)]
        by_day = {d: {"date": d, "sales_cents": 0, "count": 0} for d in days}
        t = {"sales_cents": 0, "fees_cents": 0, "refunds_cents": 0, "net_cents": 0, "count": 0}
        for p in payments:
            d = central_date(_parse(p["created_at"]))
            if d in by_day:
                by_day[d]["sales_cents"] += p["amount_cents"]
                by_day[d]["count"] += 1
            if d == today:
                t["sales_cents"] += p["amount_cents"]
                t["fees_cents"] += p["fee_cents"]
                t["refunds_cents"] += p.get("refunded_cents", 0)
                t["count"] += 1
        t["net_cents"] = t["sales_cents"] - t["fees_cents"] - t["refunds_cents"]
        return {"today": t, "last_7_days": [by_day[d] for d in days],
                "next_payout": {"amount_cents": max(t["net_cents"], 0),
                                "scheduled_for": "18:00 America/Chicago"}}

    def get_payment(self, pid):
        p = self.store.get("payments", pid)
        if not p:
            raise ApiError(404, "not_found", "No payment with that id.")
        return p

    def get_receipt(self, rid):
        pid = "pay_" + rid[5:] if rid.startswith("rcpt_") else rid
        p = self.store.get("payments", pid)
        if not p:
            raise ApiError(404, "not_found", "No receipt with that id.")
        return {"id": p["receipt_id"], "payment_id": p["id"], "merchant": MERCHANT["name"],
                "created_at": p["created_at"], "items": p["items"],
                "amount_display": p.get("amount_display", cents_to_display(p["amount_cents"])),
                "card_last4": p["card_last4"], "receipt_url": p["receipt_url"],
                "status": p["status"]}

    # ---- refunds (full refund only in Module 1)
    def create_refund(self, body):
        pid = str(body.get("payment_id", ""))
        p = self.get_payment(pid)
        if p["status"] == "refunded" or p.get("refunded_cents", 0) >= p["amount_cents"]:
            raise ApiError(409, "already_refunded", "This payment was already refunded.")
        now = _now()
        refund = {"id": _new_id("ref"), "payment_id": pid, "amount_cents": p["amount_cents"],
                  "created_at": _iso(now), "reason": "requested_by_customer"}
        self.store.put("refunds", refund)
        p["status"] = "refunded"
        p["refunded_cents"] = p["amount_cents"]
        self.store.put("payments", p)
        self.store.put("ledger", {"id": _new_id("led"), "created_at": refund["created_at"],
                                  "type": "refund", "payment_id": pid,
                                  "amount_cents": -p["amount_cents"]})
        self.store.emit("RefundIssued", {"refund_id": refund["id"], "payment_id": pid,
                                         "amount_cents": refund["amount_cents"]})
        return refund

    def list_refunds(self):
        r = self.store.recent("refunds", days=30)
        r.sort(key=lambda x: x["created_at"], reverse=True)
        return r[:100]

    # ---- payouts (called by the legacy server's cron every evening)
    def run_payout(self, cron_file="", host=""):
        now = _now()
        today = central_date(now)
        payments = self.store.recent("payments", days=2)
        net = 0
        for p in payments:
            if central_date(_parse(p["created_at"])) == today:
                net += p["net_cents"] - p.get("refunded_cents", 0)
        payout = {"id": _new_id("po"), "amount_cents": max(net, 0), "created_at": _iso(now),
                  "date": today, "bank": MERCHANT["bank"], "run_by": "legacy-cron",
                  "cron_file": cron_file or "unknown", "host": host or "novapay-payouts-legacy",
                  "merchant_id": MERCHANT["id"]}
        self.store.put("payouts", payout)
        self.store.put("ledger", {"id": _new_id("led"), "created_at": payout["created_at"],
                                  "type": "payout", "payout_id": payout["id"],
                                  "amount_cents": -payout["amount_cents"]})
        self.store.emit("PayoutSent", {"payout_id": payout["id"], "amount_cents": payout["amount_cents"]})
        return payout

    def list_payouts(self):
        po = self.store.recent("payouts", days=14)
        po.sort(key=lambda x: x["created_at"], reverse=True)
        _, summary = self.list_payments(limit=1)
        return po[:60], summary["next_payout"]

    # ---- the traffic robot: a few coffees an hour
    def robot_purchase(self):
        weights = [("oat-latte", 5), ("espresso", 3), ("cold-brew", 3), ("chai", 2),
                   ("croissant", 2), ("blueberry-muffin", 2), ("choc-cookie", 2), ("avocado-toast", 1)]
        pool = [i for i, w in weights for _ in range(w)]
        n = random.choice([1, 1, 1, 2, 2, 3])
        items = {}
        for _ in range(n):
            k = random.choice(pool)
            items[k] = items.get(k, 0) + 1
        body = {"items": [{"id": k, "qty": q} for k, q in items.items()], "card_number": TEST_CARD}
        return self.create_payment(body, source="robot")[0]


def _parse(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def render_receipt_html(r):
    rows = "".join(
        f"<tr><td>{l['qty']} × {l['name']}</td><td style='text-align:right'>${l['price']}</td></tr>"
        for l in r["items"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Receipt {r['id']} · {r['merchant']}</title>
<style>body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#f6f7fb;color:#111827;margin:0;padding:32px 16px}}
.card{{max-width:420px;margin:0 auto;background:#fff;border:1px solid #e5e7eb;border-radius:16px;padding:28px}}
h1{{font-size:20px;margin:0 0 4px}}.muted{{color:#6b7280;font-size:13px}}table{{width:100%;border-collapse:collapse;margin:20px 0}}
td{{padding:8px 0;border-bottom:1px solid #f0f1f5;font-size:15px}}.total{{font-size:22px;font-weight:700;display:flex;justify-content:space-between}}</style>
</head><body><div class="card"><h1>{r['merchant']}</h1><div class="muted">Austin, TX · Receipt {r['id']}</div>
<table>{rows}</table><div class="total"><span>Total</span><span>{r['amount_display']}</span></div>
<p class="muted">Paid with card ending {r['card_last4']} · {r['created_at']} UTC</p>
<p class="muted">Processed by NovaPay. NovaPay is a fictional company created for The Cloud Bootcamp's AI Agents Bootcamp.</p>
</div></body></html>"""


# --------------------------------------------------------------------------- router
APP = None


def _app():
    global APP
    if APP is None:
        APP = NovaPay()
    return APP


def route(method, path, body, headers, query):
    app = _app()
    parts = [p for p in path.split("/") if p]
    if parts and parts[0] == "api":
        parts = parts[1:]
    key = (method, "/".join(parts[:2]) if parts else "")

    if method == "GET" and parts == ["health"]:
        return 200, {"ok": True, "service": "novapay-api", "version": VERSION}
    if method == "GET" and parts == ["menu"]:
        return 200, {"merchant": MERCHANT, "items": MENU}
    if method == "POST" and parts == ["payments"]:
        payment, receipt = app.create_payment(body)
        return 201, {"payment": payment, "receipt": receipt}
    if method == "GET" and parts == ["payments"]:
        limit = min(int(query.get("limit", 50) or 50), 200)
        payments, summary = app.list_payments(limit)
        return 200, {"payments": payments, "summary": summary}
    if method == "GET" and len(parts) == 2 and parts[0] == "payments":
        return 200, {"payment": app.get_payment(parts[1])}
    if method == "GET" and len(parts) == 2 and parts[0] == "receipts":
        return 200, {"receipt": app.get_receipt(parts[1])}
    if method == "POST" and parts == ["refunds"]:
        return 201, {"refund": app.create_refund(body)}
    if method == "GET" and parts == ["refunds"]:
        return 200, {"refunds": app.list_refunds()}
    if method == "GET" and parts == ["payouts"]:
        payouts, nxt = app.list_payouts()
        return 200, {"payouts": payouts, "next_payout": nxt}
    if method == "POST" and parts == ["payouts", "run"]:
        token = headers.get("x-legacy-token", "")
        expected = os.environ.get("LEGACY_TOKEN", "")
        if not expected or token != expected:
            raise ApiError(403, "forbidden", "Only the payouts server may run payouts.")
        return 201, {"payout": app.run_payout(body.get("cron_file", ""), body.get("host", ""))}
    if method == "GET" and parts == ["status"]:
        import novapay_status
        return 200, novapay_status.get_status(app.store, refresh=query.get("refresh") == "1")
    raise ApiError(404, "not_found", f"No route for {method} /api/{'/'.join(parts)} ({key})")


def handle(method, path, body_text, headers, query):
    try:
        body = json.loads(body_text) if body_text else {}
        if not isinstance(body, dict):
            body = {}
    except ValueError:
        return 400, {"error": "bad_json", "message": "The request body is not valid JSON."}
    try:
        return route(method, path, body, headers, query)
    except ApiError as e:
        return e.status, {"error": e.code, "message": e.message}


def handler(event, context):
    """Lambda entry point: API Gateway HTTP API (payload 2.0) or the traffic robot."""
    if event.get("source") == "novapay.robot" or event.get("robot"):
        p = _app().robot_purchase()
        print(json.dumps({"robot_purchase": p["id"], "amount_cents": p["amount_cents"]}))
        return {"ok": True, "payment_id": p["id"]}
    http = (event.get("requestContext") or {}).get("http") or {}
    method = http.get("method", event.get("httpMethod", "GET"))
    path = event.get("rawPath") or event.get("path") or "/"
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    query = event.get("queryStringParameters") or {}
    body = event.get("body") or ""
    if event.get("isBase64Encoded") and body:
        body = base64.b64decode(body).decode()
    started = time.time()
    status, payload = handle(method, path, body, headers, query)
    print(json.dumps({"method": method, "path": path, "status": status,
                      "ms": int((time.time() - started) * 1000)}))
    return _resp(status, payload)
