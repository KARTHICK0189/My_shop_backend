from django.contrib import admin
from . import models

for m in (models.Shop, models.Employee, models.Customer, models.Pledge, models.GoldItem,
          models.InterestRecord, models.Payment, models.Redemption, models.Receipt, models.Feedback, models.ItemMaster, models.InterestSlab, models.SmsLog):
    admin.site.register(m)
