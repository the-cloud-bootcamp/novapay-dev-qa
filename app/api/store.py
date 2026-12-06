"""Where NovaPay keeps its data.

DynamoStore: the real thing in AWS (four DynamoDB tables + the receipts bucket + the EventBridge bus).
MemoryStore: a copy in memory for `novapay dev` and the tests (nothing leaves your computer).
"""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

TABLES = ("payments", "refunds", "payouts", "ledger")
MERCHANT_ID = "bean-and-bloom"


def _cutoff(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _plain(v):
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


class MemoryStore:
    def __init__(self):
        self.data = {t: {} for t in TABLES}
        self.receipts = {}
        self.events = []

    def put(self, table, item):
        item.setdefault("merchant_id", MERCHANT_ID)
        self.data[table][item["id"]] = json.loads(json.dumps(item))

    def get(self, table, key):
        v = self.data[table].get(key)
        return json.loads(json.dumps(v)) if v else None

    def recent(self, table, days=7):
        c = _cutoff(days)
        return [json.loads(json.dumps(v)) for v in self.data[table].values() if v["created_at"] >= c]

    def receipt_url(self, rid):
        return f"/local-receipts/{rid}.html"

    def put_receipt(self, rid, html):
        self.receipts[rid] = html

    def emit(self, detail_type, detail):
        self.events.append({"detail-type": detail_type, "detail": detail})

    def clear(self):
        self.__init__()


class DynamoStore:
    def __init__(self):
        import boto3
        self.prefix = os.environ.get("TABLE_PREFIX", "novapay-")
        self.ddb = boto3.resource("dynamodb")
        from botocore.config import Config
        self.s3 = boto3.client("s3", config=Config(max_pool_connections=32))
        self.events = boto3.client("events")
        self.bucket = os.environ.get("RECEIPTS_BUCKET", "")
        self.bus = os.environ.get("EVENT_BUS", "novapay")
        self._t = {}

    def table(self, name):
        if name not in self._t:
            self._t[name] = self.ddb.Table(self.prefix + name)
        return self._t[name]

    def put(self, table, item):
        item.setdefault("merchant_id", MERCHANT_ID)
        self.table(table).put_item(Item=item)

    def get(self, table, key):
        r = self.table(table).get_item(Key={"id": key})
        return _plain(r["Item"]) if "Item" in r else None

    def recent(self, table, days=7):
        from boto3.dynamodb.conditions import Key
        out, kw = [], {
            "IndexName": "by_merchant",
            "KeyConditionExpression": Key("merchant_id").eq(MERCHANT_ID) & Key("created_at").gte(_cutoff(days)),
        }
        while True:
            r = self.table(table).query(**kw)
            out.extend(_plain(i) for i in r.get("Items", []))
            if "LastEvaluatedKey" not in r:
                return out
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def receipt_url(self, rid):
        return f"https://{self.bucket}.s3.amazonaws.com/receipts/{rid}.html"

    def put_receipt(self, rid, html):
        if self.bucket:
            self.s3.put_object(Bucket=self.bucket, Key=f"receipts/{rid}.html", Body=html.encode(),
                               ContentType="text/html; charset=utf-8")

    def emit(self, detail_type, detail):
        try:
            self.events.put_events(Entries=[{"Source": "novapay.api", "DetailType": detail_type,
                                             "Detail": json.dumps(detail), "EventBusName": self.bus}])
        except Exception as e:  # events are best effort: a payment never fails because of them
            print(json.dumps({"warn": "event_not_sent", "error": str(e)}))


_MEMORY = None


def from_env():
    global _MEMORY
    if os.environ.get("NOVAPAY_STORE", "dynamodb") == "memory":
        if _MEMORY is None:
            _MEMORY = MemoryStore()
        return _MEMORY
    return DynamoStore()
