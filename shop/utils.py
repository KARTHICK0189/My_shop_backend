from datetime import date

from django.conf import settings

from .models import Receipt


def next_number(prefix, model, field, width=4):
    last = model.objects.order_by("-id").first()
    n = (last.pk if last else 0) + 1
    while model.objects.filter(**{field: f"{prefix}{n:0{width}d}"}).exists():
        n += 1
    return f"{prefix}{n:0{width}d}"


def refresh_pledge_statuses():
    """Due date mudinja ACTIVE pledge-ah OVERDUE-nu maathum."""
    from .models import Pledge
    Pledge.objects.filter(status=Pledge.ACTIVE, due_date__lt=date.today()).update(status=Pledge.OVERDUE)


def create_receipt(pledge, amount, receipt_type, payment=None):
    return Receipt.objects.create(
        receipt_number=next_number("", Receipt, "receipt_number", 7),
        pledge=pledge, payment=payment, receipt_type=receipt_type, amount=amount,
    )


def build_alert(pledge):
    """Customer-ku kaattura warning message (Tamil + English)."""
    if pledge.status == "REDEEMED":
        return None
    left = pledge.days_left
    if left < 0:
        return {
            "level": "danger", "pledge_number": pledge.pledge_number, "days_left": left,
            "message": f"எச்சரிக்கை: அடகு {pledge.pledge_number} முதிர்வு தேதி ({pledge.due_date}) முடிந்து {abs(left)} நாட்கள் ஆகிவிட்டது. "
                       f"உடனே வட்டி செலுத்தி திருப்பவும். / Pledge {pledge.pledge_number} is overdue by {abs(left)} days.",
        }
    if left <= settings.ALERT_DAYS:
        return {
            "level": "warning", "pledge_number": pledge.pledge_number, "days_left": left,
            "message": f"நினைவூட்டல்: அடகு {pledge.pledge_number} முதிர்வு தேதி {pledge.due_date} (இன்னும் {left} நாட்கள்). "
                       f"/ Pledge {pledge.pledge_number} is due in {left} days.",
        }
    return None
