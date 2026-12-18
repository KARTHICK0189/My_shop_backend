import calendar
from datetime import date
from decimal import Decimal

from rest_framework import serializers

from django.db.models import Q

from .models import (Customer, Employee, Feedback, GoldItem, InterestRecord, InterestSlab, ItemMaster,
                     Payment, Pledge, Receipt, Redemption, Shop, SmsLog)
from .utils import build_alert, next_number


def add_months(d, months):
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


class ShopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shop
        fields = "__all__"


class EmployeeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Employee
        fields = "__all__"


class CustomerSerializer(serializers.ModelSerializer):  # admin view (full details)
    pledge_count = serializers.SerializerMethodField()
    address = serializers.CharField(read_only=True)

    class Meta:
        model = Customer
        exclude = ["user"]
        read_only_fields = ["customer_id", "created_at"]

    def get_pledge_count(self, obj):
        return obj.pledges.count()


class CustomerListSerializer(CustomerSerializer):  # list-la photo vendaam (heavy)
    class Meta(CustomerSerializer.Meta):
        exclude = ["user", "photo"]


class CustomerSelfSerializer(serializers.ModelSerializer):  # customer view (doc number masked)
    doc_number = serializers.SerializerMethodField()
    address = serializers.CharField(read_only=True)

    class Meta:
        model = Customer
        fields = ["customer_id", "title", "name", "father_name", "mobile", "address", "email",
                  "doc_proof", "doc_number", "photo"]

    def get_doc_number(self, obj):
        return ("XXXXXXXX" + obj.doc_number[-4:]) if obj.doc_number else ""


class ItemMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemMaster
        fields = "__all__"


class InterestSlabSerializer(serializers.ModelSerializer):
    class Meta:
        model = InterestSlab
        fields = "__all__"


class SmsLogSerializer(serializers.ModelSerializer):
    pledge_number = serializers.CharField(source="pledge.pledge_number", read_only=True)
    customer_name = serializers.CharField(source="pledge.customer.name", read_only=True)

    class Meta:
        model = SmsLog
        fields = "__all__"


class GoldItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = GoldItem
        exclude = ["pledge"]


class PaymentSerializer(serializers.ModelSerializer):
    pledge_number = serializers.CharField(source="pledge.pledge_number", read_only=True)
    customer_name = serializers.CharField(source="pledge.customer.name", read_only=True)

    class Meta:
        model = Payment
        fields = "__all__"


class ReceiptSerializer(serializers.ModelSerializer):
    pledge_number = serializers.CharField(source="pledge.pledge_number", read_only=True)
    customer_name = serializers.CharField(source="pledge.customer.name", read_only=True)
    customer_id = serializers.CharField(source="pledge.customer.customer_id", read_only=True)
    payment_method = serializers.CharField(source="payment.method", read_only=True, default="")
    shop = serializers.SerializerMethodField()

    class Meta:
        model = Receipt
        fields = "__all__"

    def get_shop(self, obj):
        s = Shop.objects.first()
        return ShopSerializer(s).data if s else {"name": "Adagu Kadai"}


class RedemptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Redemption
        fields = "__all__"


class InterestRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = InterestRecord
        fields = "__all__"


class FeedbackSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta:
        model = Feedback
        fields = "__all__"
        read_only_fields = ["customer"]


class PledgeSerializer(serializers.ModelSerializer):
    items = GoldItemSerializer(many=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_code = serializers.CharField(source="customer.customer_id", read_only=True)
    days_left = serializers.IntegerField(read_only=True)
    alert = serializers.SerializerMethodField()
    interest = serializers.SerializerMethodField()
    payments = PaymentSerializer(many=True, read_only=True)
    redemption = RedemptionSerializer(read_only=True)
    total_net_weight = serializers.SerializerMethodField()

    class Meta:
        model = Pledge
        fields = ["id", "pledge_number", "customer", "customer_name", "customer_code", "employee",
                  "pledge_date", "due_date", "amount", "interest_rate", "item_value", "status", "remarks",
                  "days_left", "alert", "interest", "items", "payments", "redemption",
                  "total_net_weight", "created_at"]
        read_only_fields = ["pledge_number", "status"]
        extra_kwargs = {"due_date": {"required": False}, "interest_rate": {"required": False}}

    def get_alert(self, obj):
        return build_alert(obj)

    def get_interest(self, obj):
        return obj.calc_interest()

    def get_total_net_weight(self, obj):
        return sum((i.net_weight * i.quantity for i in obj.items.all()), Decimal("0"))

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("Kurainja pattcham oru gold item venum.")
        return items

    def create(self, validated):
        items = validated.pop("items")
        shop = Shop.objects.first()
        pdate = validated.get("pledge_date") or date.today()
        if "interest_rate" not in validated:
            amt = validated["amount"]
            slab = (InterestSlab.objects.filter(min_amount__lte=amt)
                    .filter(Q(max_amount__isnull=True) | Q(max_amount__gte=amt)).order_by("-min_amount").first())
            if slab:
                validated["interest_rate"] = slab.rate
            elif shop:
                validated["interest_rate"] = shop.default_interest_rate
        if "due_date" not in validated:
            validated["due_date"] = add_months(pdate, shop.default_duration_months if shop else 12)
        pledge = Pledge.objects.create(
            pledge_number=next_number("", Pledge, "pledge_number", 6), **validated)
        GoldItem.objects.bulk_create([GoldItem(pledge=pledge, **i) for i in items])
        return pledge

    def update(self, instance, validated):
        items = validated.pop("items", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        if items is not None:
            instance.items.all().delete()
            GoldItem.objects.bulk_create([GoldItem(pledge=instance, **i) for i in items])
        return instance


class MyPledgeSerializer(PledgeSerializer):
    """Customer-ku kaattura pledge - employee, remarks maathiri internal data illa."""
    class Meta(PledgeSerializer.Meta):
        fields = [f for f in PledgeSerializer.Meta.fields if f not in ("employee", "remarks")]
