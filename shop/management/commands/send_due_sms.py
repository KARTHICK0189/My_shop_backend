from django.core.management.base import BaseCommand

from shop.sms import run_due_sms


class Command(BaseCommand):
    help = "Due / overdue pledge customers-ku SMS anuppum (manual test-ku)."

    def handle(self, *args, **opts):
        self.stdout.write(str(run_due_sms()))
