from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.contrib.auth.models import User
from django.db import models
from django.db.models import Sum


def money(v):
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Shop(models.Model):  # கடை விவரங்கள்
    name = models.CharField(max_length=150, default="Adagu Kadai")
    owner_name = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=15, blank=True)
    license_number = models.CharField(max_length=50, blank=True)
    default_interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=2)  # % per month
    default_duration_months = models.PositiveIntegerField(default=12)

    def __str__(self):
        return self.name


class Employee(models.Model):  # ஊழியர் விவரங்கள்
    shop = models.ForeignKey(Shop, null=True, blank=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15, blank=True)
    role = models.CharField(max_length=50, blank=True)
    salary = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    joined_on = models.DateField(default=date.today)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Customer(models.Model):  # வாடிக்கையாளர் + Customer Login
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="customer")
    customer_id = models.CharField(max_length=20, unique=True)  # அடையாள எண் e.g. 0000296 (login username)
    title = models.CharField(max_length=10, blank=True)  # திரு / திருமதி
    name = models.CharField(max_length=100)
    father_name = models.CharField(max_length=100, blank=True)  # தகப்பனார் பெயர்
    door_no = models.CharField(max_length=20, blank=True)  # கதவு எண்
    street1 = models.CharField(max_length=100, blank=True)  # தெரு 1
    street2 = models.CharField(max_length=100, blank=True)  # தெரு 2
    town = models.CharField(max_length=100, blank=True)  # ஊர் பெயர்
    city = models.CharField(max_length=100, blank=True)  # நகரம்
    pincode = models.CharField(max_length=6, blank=True)
    mobile = models.CharField(max_length=15)  # தொலைபேசி எண் (SMS inge pogum)
    email = models.EmailField(blank=True)
    doc_proof = models.CharField(max_length=30, blank=True)  # ஆவண ஆதாரம்
    doc_number = models.CharField(max_length=30, blank=True)  # ஆவண எண்
    photo = models.TextField(blank=True)  # camera/upload photo (data URL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    @property
    def address(self):
        parts = [self.door_no, self.street1, self.street2, self.town, self.city, self.pincode]
        return ", ".join(p for p in parts if p)

    def __str__(self):
        return f"{self.customer_id} - {self.name}"


class Pledge(models.Model):  # அடகு விவரங்கள்
    ACTIVE, OVERDUE, REDEEMED = "ACTIVE", "OVERDUE", "REDEEMED"
    STATUS = [(ACTIVE, "Active"), (OVERDUE, "Overdue"), (REDEEMED, "Redeemed")]

    pledge_number = models.CharField(max_length=20, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="pledges")
    employee = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL)
    pledge_date = models.DateField(default=date.today)
    due_date = models.DateField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=2)  # % per month
    status = models.CharField(max_length=10, choices=STATUS, default=ACTIVE)
    item_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # பொருளின் மதிப்பு
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.pledge_number

    @property
    def days_left(self):
        return (self.due_date - date.today()).days

    def _sum(self, ptype):
        return self.payments.filter(payment_type=ptype).aggregate(s=Sum("amount"))["s"] or Decimal("0")

    def calc_interest(self, upto=None):
        """Simple interest: amount x rate% x (days/30). Already paid interest kazhichu."""
        if self.status == self.REDEEMED and hasattr(self, "redemption"):
            upto = self.redemption.redemption_date
        upto = upto or date.today()
        days = max((upto - self.pledge_date).days, 1)
        principal_paid = self._sum("PRINCIPAL")
        outstanding = self.amount - principal_paid
        accrued = money(self.amount * self.interest_rate / 100 * Decimal(days) / 30)
        interest_paid = self._sum("INTEREST")
        interest_due = max(accrued - interest_paid, Decimal("0"))
        return {
            "as_on": upto,
            "days": days,
            "rate": self.interest_rate,
            "principal": self.amount,
            "principal_paid": principal_paid,
            "outstanding_principal": outstanding,
            "interest_accrued": accrued,
            "interest_paid": interest_paid,
            "interest_due": interest_due,
            "total_to_redeem": money(outstanding + interest_due),
        }


class GoldItem(models.Model):  # தங்கம் / பொருள் விவரங்கள்
    pledge = models.ForeignKey(Pledge, on_delete=models.CASCADE, related_name="items")
    item_name = models.CharField(max_length=100)  # chain, ring, bangle...
    gold_type = models.CharField(max_length=20, default="Gold")  # Gold / Silver / Other
    purity = models.CharField(max_length=10, default="22K")
    gross_weight = models.DecimalField(max_digits=8, decimal_places=3)
    net_weight = models.DecimalField(max_digits=8, decimal_places=3)
    quantity = models.PositiveIntegerField(default=1)
    stone_details = models.CharField(max_length=200, blank=True)  # கல்லின் விவரம்
    description = models.CharField(max_length=200, blank=True)


class InterestRecord(models.Model):  # வட்டி விவரங்கள்
    pledge = models.ForeignKey(Pledge, on_delete=models.CASCADE, related_name="interest_records")
    calculated_on = models.DateField(default=date.today)
    days = models.PositiveIntegerField()
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    interest_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Payment(models.Model):  # பணம் செலுத்திய விவரங்கள்
    METHODS = [("CASH", "Cash"), ("UPI", "UPI"), ("CARD", "Card"), ("BANK", "Bank Transfer")]
    TYPES = [("INTEREST", "Interest"), ("PRINCIPAL", "Principal"), ("REDEMPTION", "Redemption")]
    pledge = models.ForeignKey(Pledge, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateField(default=date.today)
    method = models.CharField(max_length=10, choices=METHODS, default="CASH")
    payment_type = models.CharField(max_length=12, choices=TYPES, default="INTEREST")
    remarks = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Redemption(models.Model):  # அடகு திருப்புதல்
    pledge = models.OneToOneField(Pledge, on_delete=models.PROTECT, related_name="redemption")
    redemption_date = models.DateField(default=date.today)
    principal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    interest_amount = models.DecimalField(max_digits=12, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


class Receipt(models.Model):  # ரசீது
    receipt_number = models.CharField(max_length=20, unique=True)
    pledge = models.ForeignKey(Pledge, on_delete=models.PROTECT, related_name="receipts")
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL)
    receipt_type = models.CharField(max_length=12)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    issued_on = models.DateField(default=date.today)

    class Meta:
        ordering = ["-id"]


class Feedback(models.Model):  # புகார் / கருத்து
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="feedbacks")
    pledge = models.ForeignKey(Pledge, null=True, blank=True, on_delete=models.SET_NULL)
    message = models.TextField()
    rating = models.PositiveSmallIntegerField(default=5)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class ItemMaster(models.Model):  # பொருள்களின் விவரம் (Stud, Chain, Ring, Necklace...)
    name = models.CharField(max_length=100, unique=True)
    item_type = models.CharField(max_length=20, default="Gold")

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class InterestSlab(models.Model):  # வட்டி விதம் (அடமானத் தொகை - வட்டி)
    name = models.CharField(max_length=60, default="சாதாரண வட்டி")
    min_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    max_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)  # blank = no limit
    rate = models.DecimalField(max_digits=5, decimal_places=2)  # % per month

    class Meta:
        ordering = ["min_amount"]


class SmsLog(models.Model):  # customer-ku anuppina SMS record
    pledge = models.ForeignKey(Pledge, on_delete=models.CASCADE, related_name="sms_logs")
    kind = models.CharField(max_length=10)  # BEFORE / DUE / OVERDUE
    phone = models.CharField(max_length=15, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=10)  # SENT / FAILED / SIMULATED
    response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
