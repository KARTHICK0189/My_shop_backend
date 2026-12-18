from django.core.management.base import BaseCommand

from shop.models import Pledge
from shop.utils import build_alert, refresh_pledge_statuses


class Command(BaseCommand):
    help = "Due date mudinja pledge-ah OVERDUE aakki, warning list print pannum (daily cron-la run pannalam)."

    def handle(self, *args, **opts):
        refresh_pledge_statuses()
        for p in Pledge.objects.exclude(status="REDEEMED").select_related("customer"):
            a = build_alert(p)
            if a:
                self.stdout.write(f"[{a['level'].upper()}] {p.customer.name} ({p.customer.mobile}) - {a['message']}")
        self.stdout.write(self.style.SUCCESS("Done."))
