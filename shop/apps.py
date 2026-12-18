import os
import sys
from datetime import datetime, timedelta

from django.apps import AppConfig


def _job():
    from django.db import close_old_connections
    from .sms import run_due_sms
    close_old_connections()
    try:
        print("[SMS] due check:", run_due_sms())
    except Exception as e:  # scheduler thread seththu pogaama
        print("[SMS] error:", e)
    finally:
        close_old_connections()


class ShopConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "shop"

    def ready(self):
        from django.conf import settings
        # runserver-la mattum auto scheduler start (reloader-oda rendu process-la oru thadava)
        if not settings.SMS_AUTO or "runserver" not in sys.argv:
            return
        if os.environ.get("RUN_MAIN") != "true" and "--noreload" not in sys.argv:
            return
        from apscheduler.schedulers.background import BackgroundScheduler
        sched = BackgroundScheduler(timezone="Asia/Kolkata")
        sched.add_job(_job, "cron", hour=settings.SMS_HOUR, minute=0, id="due_sms")
        # PC late-ah on aanaalum miss aagaama: start aana 20 sec-la oru check (dupe aagaadhu)
        sched.add_job(_job, "date", run_date=datetime.now(sched.timezone) + timedelta(seconds=20), id="due_sms_boot")
        sched.start()
