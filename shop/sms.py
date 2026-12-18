import json
import re
import urllib.error
import urllib.request
from datetime import date, timedelta

from django.conf import settings

from .models import Pledge, Shop, SmsLog


def clean_phone(p):
    digits = re.sub(r"\D", "", p or "")
    return digits[-10:] if len(digits) >= 10 else ""


def send_sms(phone, message):
    """returns (status, response). Fast2SMS Quick SMS (route=q) - Tamil unicode support."""
    if settings.SMS_PROVIDER == "fast2sms":
        if not settings.FAST2SMS_API_KEY:
            return "FAILED", "FAST2SMS_API_KEY .env-la illa"
        req = urllib.request.Request(
            "https://www.fast2sms.com/dev/bulkV2",
            data=json.dumps({"route": "q", "message": message, "numbers": phone}).encode("utf-8"),
            headers={"authorization": settings.FAST2SMS_API_KEY, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return "FAILED", e.read().decode("utf-8", "replace")[:500]
        except Exception as e:  # network down etc.
            return "FAILED", str(e)[:500]
        try:
            ok = json.loads(body).get("return") is True
        except ValueError:
            ok = False
        return ("SENT" if ok else "FAILED"), body[:500]
    print(f"[SMS-SIMULATED] {phone}: {message}")
    return "SIMULATED", "console mode - nijamaana SMS anuppala (.env-la SMS_PROVIDER=fast2sms maathunga)"


def build_message(p, kind, shop):
    due = p.due_date.strftime("%d-%m-%Y")
    shop_name = shop.name if shop else "அடகு கடை"
    tail = f" {shop.phone}" if shop and shop.phone else ""
    if kind == "BEFORE":
        body = f"அடகு எண் {p.pledge_number} முதிர்வு தேதி {due} ({p.days_left} நாட்கள் உள்ளது). வட்டி செலுத்தவும்."
    elif kind == "DUE":
        body = f"அடகு எண் {p.pledge_number} முதிர்வு தேதி இன்று ({due}) முடிகிறது. உடனே தொடர்பு கொள்ளவும்."
    else:
        body = f"அடகு எண் {p.pledge_number} முதிர்வு தேதி {due} முடிந்துவிட்டது. உடனே வட்டி செலுத்தி திருப்பவும்."
    return f"{shop_name}: {p.customer.name}, {body}{tail}"


def decide_kind(p, today):
    left = (p.due_date - today).days
    done = p.sms_logs.exclude(status="FAILED")
    if left < 0:
        last = done.filter(kind="OVERDUE").first()  # newest first
        if not last or last.created_at.date() <= today - timedelta(days=settings.SMS_REPEAT_DAYS):
            return "OVERDUE"
    elif left == 0:
        if not done.filter(kind="DUE").exists():
            return "DUE"
    elif left <= settings.ALERT_DAYS:
        if not done.filter(kind="BEFORE").exists():
            return "BEFORE"
    return None


def run_due_sms():
    """Dhinamum run aagum: due/overdue pledge-ku SMS. Same message dupe aagaadhu."""
    from .utils import refresh_pledge_statuses
    refresh_pledge_statuses()
    shop = Shop.objects.first()
    today = date.today()
    summary = {"sent": 0, "simulated": 0, "failed": 0, "checked": 0}
    for p in Pledge.objects.exclude(status=Pledge.REDEEMED).select_related("customer"):
        summary["checked"] += 1
        kind = decide_kind(p, today)
        if not kind:
            continue
        phone = clean_phone(p.customer.mobile)
        msg = build_message(p, kind, shop)
        if not phone:
            status, resp = "FAILED", "Mobile number sari illa"
        else:
            status, resp = send_sms(phone, msg)
        SmsLog.objects.create(pledge=p, kind=kind, phone=phone, message=msg, status=status, response=resp)
        summary[status.lower()] += 1
    return summary
