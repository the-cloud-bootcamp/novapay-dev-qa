"""NovaPay status page checks.

Every row is computed from a real check in the AWS account, so when a student fixes something the row turns green
by itself. Runs every 5 minutes (function novapay-status) and on demand from GET /api/status (cached 90 s).
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone

CACHE = {"at": 0, "data": None}
LEGACY_NAME = "novapay-payouts-legacy"
HEARTBEAT_PARAM = "/novapay/legacy/heartbeat"


def _now():
    return datetime.now(timezone.utc)


def _row(area, state, summary, details=None, tracks=None):
    return {"area": area, "state": state, "summary": summary, "details": details or [], "tracks": tracks or []}


def _money(cents):
    return f"${cents // 100:,}.{cents % 100:02d}"


class Checks:
    def __init__(self, store):
        import boto3
        self.store = store
        self.ec2 = boto3.client("ec2")
        self.cw = boto3.client("cloudwatch")
        self.s3 = boto3.client("s3")
        self.ssm = boto3.client("ssm")
        self.budgets = boto3.client("budgets")
        self.receipts = os.environ.get("RECEIPTS_BUCKET", "")
        self.backups = os.environ.get("BACKUPS_BUCKET", "")
        self.budget_name = os.environ.get("BUDGET_NAME", "novapay-budget")
        self.account = os.environ.get("ACCOUNT_ID", "")
        self._hb = None

    def heartbeat(self):
        if self._hb is None:
            try:
                v = self.ssm.get_parameter(Name=HEARTBEAT_PARAM)["Parameter"]["Value"]
                self._hb = json.loads(v)
            except Exception:
                self._hb = {}
        return self._hb

    def legacy_instance(self):
        r = self.ec2.describe_instances(Filters=[
            {"Name": "tag:Name", "Values": [LEGACY_NAME]},
            {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
        for res in r["Reservations"]:
            for i in res["Instances"]:
                return i
        return None

    # ---------------------------------------------------------------- rows
    def checkout(self):
        alarms, kw = [], {"AlarmTypes": ["MetricAlarm"]}
        while True:
            r = self.cw.describe_alarms(**kw)
            for a in r["MetricAlarms"]:
                dims = {d["Name"]: d["Value"] for d in a.get("Dimensions", [])}
                for m in a.get("Metrics", []) or []:
                    st = (m.get("MetricStat") or {}).get("Metric") or {}
                    dims.update({d["Name"]: d["Value"] for d in st.get("Dimensions", [])})
                api_id = os.environ.get("HTTP_API_ID")
                if dims.get("FunctionName") == "novapay-api" or (api_id and dims.get("ApiId") == api_id):
                    alarms.append(a["AlarmName"])
            if not r.get("NextToken"):
                break
            kw["NextToken"] = r["NextToken"]
        end = _now()
        start = end - timedelta(minutes=15)

        def total(metric):
            s = self.cw.get_metric_statistics(Namespace="AWS/Lambda", MetricName=metric,
                                              Dimensions=[{"Name": "FunctionName", "Value": "novapay-api"}],
                                              StartTime=start, EndTime=end, Period=900, Statistics=["Sum"])
            return sum(p["Sum"] for p in s["Datapoints"])
        errors, calls = total("Errors"), total("Invocations")
        details = []
        state = "green"
        if calls and errors / calls > 0.05:
            state = "red"
            details.append(f"{int(errors)} of {int(calls)} API calls failed in the last 15 minutes")
        if not alarms:
            state = "amber" if state == "green" else state
            details.append("No alarm on the API (novapay-api): if checkout breaks, nobody is told")
            summary = "Checkout works, but nobody is told if it breaks" if state == "amber" else "Checkout is failing"
        else:
            details.append(f"Alarms watching the API: {', '.join(sorted(alarms))}")
            summary = "Checkout healthy and watched" if state == "green" else "Checkout is failing"
        return _row("Checkout", state, summary, details, [1, 3])

    def payouts(self):
        po = self.store.recent("payouts", days=7)
        if not po:
            return _row("Payouts", "amber", "No payouts in the last 7 days", [], [1])
        by_date = {}
        for p in po:
            by_date.setdefault(p.get("date") or p["created_at"][:10], []).append(p)
        doubled = {d: v for d, v in by_date.items() if len(v) > 1}
        if doubled:
            extra = sum(sum(x["amount_cents"] for x in v) - v[0]["amount_cents"] for v in doubled.values())
            files = sorted({x.get("cron_file", "?") for v in doubled.values() for x in v})
            return _row("Payouts", "red", f"Bean & Bloom was paid twice on {len(doubled)} evenings",
                        [f"{_money(extra)} sent by mistake in the last 7 days",
                         f"Each evening two payouts arrive at 18:00, from: {', '.join(files)}"], [1, 4])
        return _row("Payouts", "green", "One payout per evening", [f"{len(po)} payouts in the last 7 days"], [1])

    def data(self):
        hb = self.heartbeat()
        objs = []
        if self.backups:
            r = self.s3.list_objects_v2(Bucket=self.backups, MaxKeys=1000)
            objs = r.get("Contents", [])
        details = []
        age = hb.get("backup_age_days")
        if objs:
            newest = max(o["LastModified"] for o in objs)
            s3_age = (_now() - newest).days
            details.append(f"Newest backup in S3: {s3_age} days old")
            if age is None:
                age = s3_age
        else:
            details.append(f"The backups bucket ({self.backups or 'novapay-backups'}) is empty: no copy outside the server")
        if age is None:
            return _row("Data", "grey", "Backup age unknown (the legacy server has not reported yet)", details, [1, 4])
        details.insert(0, f"Last payouts backup: {age} days ago")
        if age > 2 or not objs:
            return _row("Data", "red", f"Last payouts backup {age} days ago", details, [1, 4])
        return _row("Data", "green", "Payouts backed up", details, [1, 4])

    def legacy(self):
        inst = self.legacy_instance()
        if not inst:
            return _row("Legacy server", "grey", "The payouts server was not found", [], [1, 2, 4])
        state = inst["State"]["Name"]
        disk = None
        try:
            end = _now()
            s = self.cw.get_metric_statistics(Namespace="NovaPay/Legacy", MetricName="DiskUsedPercent",
                                              Dimensions=[{"Name": "Host", "Value": LEGACY_NAME}],
                                              StartTime=end - timedelta(days=7), EndTime=end, Period=300,
                                              Statistics=["Maximum"])
            if s["Datapoints"]:
                disk = round(max(s["Datapoints"], key=lambda p: p["Timestamp"])["Maximum"])
        except Exception:
            pass
        if disk is None:
            disk = self.heartbeat().get("disk")
        details = [f"{LEGACY_NAME} ({inst['InstanceId']}, {inst['InstanceType']}) is {state}"]
        if state == "stopped":
            details.append("It stops itself after 30 idle minutes and wakes at 17:55 for the payouts")
        if disk is None:
            return _row("Legacy server", "grey", f"Server {state}; disk not reported yet", details, [1, 2, 4])
        details.append(f"Disk {disk}% full" + (" (last reading before it stopped)" if state == "stopped" else ""))
        if disk >= 97:
            return _row("Legacy server", "red", f"Disk {disk}% full: payouts will fail soon", details, [1])
        if disk >= 90:
            details.append("A debug log keeps growing: when the disk is full, the payouts job stops")
            return _row("Legacy server", "amber", f"Disk {disk}% full", details, [1])
        return _row("Legacy server", "green", f"Disk {disk}% · server {state}", details, [1])

    def security(self):
        problems = []
        inst = self.legacy_instance()
        if inst:
            sg_ids = [g["GroupId"] for g in inst.get("SecurityGroups", [])]
            if sg_ids:
                for g in self.ec2.describe_security_groups(GroupIds=sg_ids)["SecurityGroups"]:
                    for p in g.get("IpPermissions", []):
                        world = any(r.get("CidrIp") == "0.0.0.0/0" for r in p.get("IpRanges", [])) or \
                            any(r.get("CidrIpv6") == "::/0" for r in p.get("Ipv6Ranges", []))
                        if not world:
                            continue
                        lo, hi = p.get("FromPort", 0), p.get("ToPort", 65535)
                        if p.get("IpProtocol") == "-1" or lo <= 22 <= hi:
                            problems.append("SSH (port 22) is open to the whole internet")
                        if p.get("IpProtocol") == "-1" or lo <= 8081 <= hi:
                            problems.append("The old admin page on port 8081 is open to the internet (with a default password)")
        if self.heartbeat().get("root_login"):
            problems.append("The root user can log in over SSH on the payouts server")
        if self.receipts:
            try:
                st = self.s3.get_bucket_policy_status(Bucket=self.receipts)["PolicyStatus"]["IsPublic"]
            except Exception:
                st = False
            if st:
                problems.append("The receipts bucket is public: anyone with a link can read a customer's receipt")
        problems = list(dict.fromkeys(problems))
        if problems:
            return _row("Security", "red", f"{len(problems)} security problems", problems, [1, 2, 4])
        return _row("Security", "green", "No open doors found", [], [1, 2, 4])

    def cost(self):
        details, state = [], "green"
        spend = None
        try:
            b = self.budgets.describe_budget(AccountId=self.account, BudgetName=self.budget_name)["Budget"]
            spend = float(b.get("CalculatedSpend", {}).get("ActualSpend", {}).get("Amount", 0))
            limit = float(b["BudgetLimit"]["Amount"])
            details.append(f"This month so far: ${spend:,.2f} of the ${limit:,.0f} budget (hard stop at ${limit:,.0f})")
            if spend >= limit * 0.8:
                state = "red"
            elif spend >= limit * 0.5:
                state = "amber"
        except Exception:
            details.append("Budget not readable")
        vols = self.ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]},
                                                  {"Name": "tag:project", "Values": ["novapay"]}])["Volumes"]
        waste = 0.0
        for v in vols:
            monthly = v["Size"] * 0.08
            waste += monthly
            details.append(f"Disk {v['VolumeId']} ({v['Size']} GB) is attached to nothing: ${monthly:.2f}/month for nothing")
        if waste:
            state = "amber" if state == "green" else state
            return _row("Cost", state, f"${waste:.2f}/month for a disk nobody uses", details, [2, 4])
        summ = f"${spend:,.2f} this month" if spend is not None else "Cost looks fine"
        return _row("Cost", state, summ, details, [2, 4])

    def agents(self):
        return _row("Agents", "grey", "Your AWS agents arrive in Module 5", [], [1, 2, 3, 4])

    def all(self):
        rows = []
        for fn, area in ((self.checkout, "Checkout"), (self.payouts, "Payouts"), (self.data, "Data"),
                         (self.legacy, "Legacy server"), (self.security, "Security"), (self.cost, "Cost"),
                         (self.agents, "Agents")):
            try:
                rows.append(fn())
            except Exception as e:
                rows.append(_row(area, "grey", "Check could not run", [type(e).__name__ + ": " + str(e)[:160]]))
        states = [r["state"] for r in rows]
        overall = "red" if "red" in states else "amber" if "amber" in states else "green"
        return {"updated_at": _now().strftime("%Y-%m-%dT%H:%M:%SZ"), "overall": overall, "rows": rows}


def compute(store):
    return Checks(store).all()


def get_status(store, refresh=False):
    if os.environ.get("NOVAPAY_STORE") == "memory":
        return {"updated_at": _now().strftime("%Y-%m-%dT%H:%M:%SZ"), "overall": "amber",
                "rows": [_row("Checkout", "green", "Local copy (novapay dev): no AWS checks here", [], [3])]}
    if not refresh and CACHE["data"] and time.time() - CACHE["at"] < 90:
        return CACHE["data"]
    data = compute(store)
    CACHE.update(at=time.time(), data=data)
    return data


def handler(event, context):
    """Scheduled every 5 minutes: compute and log the status (keeps the page fresh and the history in logs)."""
    import store as store_mod
    data = get_status(store_mod.from_env(), refresh=True)
    print(json.dumps({"status": data["overall"], "rows": {r["area"]: r["state"] for r in data["rows"]}}))
    return data
