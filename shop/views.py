import io
import secrets
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.deletion import ProtectedError
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import (Customer, Employee, Feedback, InterestRecord, InterestSlab, ItemMaster, Payment,
                     Pledge, Receipt, Redemption, Shop, SmsLog, money)
from .permissions import IsCustomer, IsShopAdmin
from .serializers import (CustomerListSerializer, CustomerSelfSerializer, CustomerSerializer,
                          EmployeeSerializer, FeedbackSerializer, InterestRecordSerializer,
                          InterestSlabSerializer, ItemMasterSerializer, MyPledgeSerializer,
                          PaymentSerializer, PledgeSerializer, ReceiptSerializer, ShopSerializer,
                          SmsLogSerializer)
from . import ai as gemini
from .sms import clean_phone, run_due_sms, send_sms
from .utils import build_alert, create_receipt, next_number, refresh_pledge_statuses


# ---------------------------------------------------------------- AUTH
class RoleLoginSerializer(TokenObtainPairSerializer):
    expected_role = None

    def validate(self, attrs):
        data = super().validate(attrs)
        u = self.user
        if u.is_staff:
            role, name = "admin", u.get_full_name() or u.username
        elif hasattr(u, "customer"):
            role, name = "customer", u.customer.name
        else:
            raise serializers.ValidationError({"detail": "Indha account-ku access illa."})
        if role != self.expected_role:
            raise serializers.ValidationError({"detail": f"Idhu {self.expected_role} login illa. Sariyaana login page use pannunga."})
        data.update(role=role, name=name, username=u.username)
        return data


class AdminLoginSerializer(RoleLoginSerializer):
    expected_role = "admin"


class CustomerLoginSerializer(RoleLoginSerializer):
    expected_role = "customer"


class AdminLoginView(TokenObtainPairView):
    serializer_class = AdminLoginSerializer


class CustomerLoginView(TokenObtainPairView):
    serializer_class = CustomerLoginSerializer


# ---------------------------------------------------------------- ADMIN
class CustomerViewSet(viewsets.ModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = CustomerSerializer

    def get_serializer_class(self):
        return CustomerListSerializer if self.action == "list" else CustomerSerializer

    def get_queryset(self):
        qs = Customer.objects.all()
        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(mobile__icontains=q) | Q(customer_id__icontains=q))
        return qs

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        password = request.data.get("password") or secrets.token_urlsafe(6)
        with transaction.atomic():
            cid = next_number("", Customer, "customer_id", 7)
            user = User.objects.create_user(username=cid, password=password,
                                            first_name=ser.validated_data["name"][:150])
            customer = ser.save(user=user, customer_id=cid)
        data = CustomerSerializer(customer).data
        data["login_username"] = cid
        data["login_password"] = password  # indha oru thadava mattum kaattum
        return Response(data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        customer = self.get_object()
        try:
            customer.user.delete()  # Customer-um cascade aagum
        except ProtectedError:
            return Response({"detail": "Indha customer-ku pledge irukku, delete panna mudiyaadhu."}, status=400)
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def reset_password(self, request, pk=None):
        customer = self.get_object()
        password = request.data.get("password") or secrets.token_urlsafe(6)
        customer.user.set_password(password)
        customer.user.save()
        return Response({"login_username": customer.customer_id, "login_password": password})


class PledgeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = PledgeSerializer

    def get_queryset(self):
        refresh_pledge_statuses()
        qs = Pledge.objects.select_related("customer", "employee").prefetch_related("items", "payments")
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("customer"):
            qs = qs.filter(customer_id=p["customer"])
        if p.get("number"):
            qs = qs.filter(pledge_number=p["number"])
        if p.get("q"):
            qs = qs.filter(Q(pledge_number__icontains=p["q"]) | Q(customer__name__icontains=p["q"])
                           | Q(customer__customer_id__icontains=p["q"]) | Q(customer__mobile__icontains=p["q"]))
        return qs

    def update(self, request, *args, **kwargs):
        if self.get_object().status == Pledge.REDEEMED:
            return Response({"detail": "Thirumbiya pledge-ah edit panna mudiyaadhu."}, status=400)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response({"detail": "Payment/receipt irukkura pledge delete panna mudiyaadhu."}, status=400)

    @action(detail=True, methods=["get", "post"])
    def interest(self, request, pk=None):
        """GET = parthuttu mattum; POST = InterestRecord-la save pannum."""
        pledge = self.get_object()
        d = request.query_params.get("date") or request.data.get("date")
        upto = date.fromisoformat(d) if d else None
        calc = pledge.calc_interest(upto)
        if request.method == "POST":
            InterestRecord.objects.create(pledge=pledge, calculated_on=calc["as_on"], days=calc["days"],
                                          rate=calc["rate"], interest_amount=calc["interest_accrued"])
        return Response(calc)

    @action(detail=True, methods=["get"])
    def interest_history(self, request, pk=None):
        return Response(InterestRecordSerializer(self.get_object().interest_records.all(), many=True).data)

    @action(detail=True, methods=["post"])
    def redeem(self, request, pk=None):
        pledge = self.get_object()
        if pledge.status == Pledge.REDEEMED:
            return Response({"detail": "Already thirumbiyaachu."}, status=400)
        calc = pledge.calc_interest()
        method = request.data.get("method", "CASH")
        with transaction.atomic():
            total = calc["total_to_redeem"]
            payment = Payment.objects.create(pledge=pledge, amount=total, method=method,
                                             payment_type="REDEMPTION", remarks="Gold redemption")
            red = Redemption.objects.create(pledge=pledge, principal_amount=calc["outstanding_principal"],
                                            interest_amount=calc["interest_due"], total_amount=total)
            pledge.status = Pledge.REDEEMED
            pledge.save()
            receipt = create_receipt(pledge, total, "REDEMPTION", payment)
        return Response({"redemption_id": red.id, "receipt": ReceiptSerializer(receipt).data})


class PaymentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     viewsets.GenericViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        qs = Payment.objects.select_related("pledge", "pledge__customer")
        if self.request.query_params.get("pledge"):
            qs = qs.filter(pledge_id=self.request.query_params["pledge"])
        return qs

    def perform_create(self, serializer):
        pledge = serializer.validated_data["pledge"]
        ptype = serializer.validated_data.get("payment_type", "INTEREST")
        if pledge.status == Pledge.REDEEMED:
            raise serializers.ValidationError({"detail": "Thirumbiya pledge-ku payment add panna mudiyaadhu."})
        if ptype == "REDEMPTION":
            raise serializers.ValidationError({"detail": "Redemption-ku 'Redeem' button use pannunga."})
        with transaction.atomic():
            payment = serializer.save()
            create_receipt(pledge, payment.amount, ptype, payment)


class ReceiptViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = ReceiptSerializer

    def get_queryset(self):
        qs = Receipt.objects.select_related("pledge", "pledge__customer", "payment")
        if self.request.query_params.get("pledge"):
            qs = qs.filter(pledge_id=self.request.query_params["pledge"])
        return qs


class EmployeeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = EmployeeSerializer
    queryset = Employee.objects.all().order_by("-id")


class AdminFeedbackViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = FeedbackSerializer
    queryset = Feedback.objects.select_related("customer")


class ShopView(APIView):
    permission_classes = [IsShopAdmin]

    def _shop(self):
        return Shop.objects.first() or Shop.objects.create()

    def get(self, request):
        return Response(ShopSerializer(self._shop()).data)

    def put(self, request):
        ser = ShopSerializer(self._shop(), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


class DashboardView(APIView):
    permission_classes = [IsShopAdmin]

    def get(self, request):
        refresh_pledge_statuses()
        open_p = Pledge.objects.exclude(status=Pledge.REDEEMED)
        zero = Decimal("0")
        today = date.today()
        return Response({
            "customers": Customer.objects.count(),
            "active_pledges": Pledge.objects.filter(status=Pledge.ACTIVE).count(),
            "overdue_pledges": Pledge.objects.filter(status=Pledge.OVERDUE).count(),
            "redeemed_pledges": Pledge.objects.filter(status=Pledge.REDEEMED).count(),
            "total_pledge_amount": open_p.aggregate(s=Sum("amount"))["s"] or zero,
            "collected_this_month": Payment.objects.filter(
                payment_date__year=today.year, payment_date__month=today.month
            ).aggregate(s=Sum("amount"))["s"] or zero,
            "employees": Employee.objects.filter(is_active=True).count(),
        })


class DueAlertsView(APIView):
    """Admin-ku: yaarukku warning anuppanum-nu list."""
    permission_classes = [IsShopAdmin]

    def get(self, request):
        refresh_pledge_statuses()
        out = []
        for p in Pledge.objects.exclude(status=Pledge.REDEEMED).select_related("customer").order_by("due_date"):
            a = build_alert(p)
            if a:
                out.append({**a, "customer_name": p.customer.name, "customer_code": p.customer.customer_id,
                            "mobile": p.customer.mobile, "pledge_id": p.id, "amount": p.amount})
        return Response(out)


class ReportsView(APIView):
    permission_classes = [IsShopAdmin]

    def get(self, request):
        p = request.query_params
        start = date.fromisoformat(p["from"]) if p.get("from") else date(date.today().year, date.today().month, 1)
        end = date.fromisoformat(p["to"]) if p.get("to") else date.today()
        pays = Payment.objects.filter(payment_date__range=(start, end))
        pledges = Pledge.objects.filter(pledge_date__range=(start, end))
        reds = Redemption.objects.filter(redemption_date__range=(start, end))
        zero = Decimal("0")
        return Response({
            "from": start, "to": end,
            "new_pledges": pledges.count(),
            "new_pledge_amount": pledges.aggregate(s=Sum("amount"))["s"] or zero,
            "redemptions": reds.count(),
            "redemption_amount": reds.aggregate(s=Sum("total_amount"))["s"] or zero,
            "payments_total": pays.aggregate(s=Sum("amount"))["s"] or zero,
            "payments_by_method": list(pays.values("method").annotate(total=Sum("amount"), count=Count("id"))),
            "payments_by_type": list(pays.values("payment_type").annotate(total=Sum("amount"), count=Count("id"))),
            "interest_collected": (pays.filter(payment_type="INTEREST").aggregate(s=Sum("amount"))["s"] or zero)
                                  + (reds.aggregate(s=Sum("interest_amount"))["s"] or zero),
        })


class ItemMasterViewSet(viewsets.ModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = ItemMasterSerializer
    queryset = ItemMaster.objects.all()

    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)


class InterestSlabViewSet(viewsets.ModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = InterestSlabSerializer
    queryset = InterestSlab.objects.all()

    @action(detail=False, methods=["get"])
    def rate(self, request):
        """?amount=50000 -> andha thogaiku vara vatti %"""
        try:
            amt = Decimal(request.query_params.get("amount", "0"))
        except Exception:
            amt = Decimal("0")
        slab = (InterestSlab.objects.filter(min_amount__lte=amt)
                .filter(Q(max_amount__isnull=True) | Q(max_amount__gte=amt)).order_by("-min_amount").first())
        if slab:
            return Response({"rate": slab.rate, "slab": slab.name})
        shop = Shop.objects.first()
        return Response({"rate": shop.default_interest_rate if shop else 2, "slab": "Shop default"})


class SmsLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = SmsLogSerializer
    queryset = SmsLog.objects.select_related("pledge", "pledge__customer")


class SendDueSmsView(APIView):
    """Admin button: ippove due/overdue check panni SMS anuppu."""
    permission_classes = [IsShopAdmin]

    def post(self, request):
        return Response(run_due_sms())


class BackupView(APIView):
    """DATABASE BACKUP - ellaa data-vum JSON file-ah download."""
    permission_classes = [IsShopAdmin]

    def get(self, request):
        buf = io.StringIO()
        call_command("dumpdata", "shop", "auth.user", indent=2, stdout=buf)
        resp = HttpResponse(buf.getvalue(), content_type="application/json")
        resp["Content-Disposition"] = f'attachment; filename="adagu_backup_{date.today()}.json"'
        return resp


# ---------------------------------------------------------------- CUSTOMER (own data only)
class MyProfileView(APIView):
    permission_classes = [IsCustomer]

    def get(self, request):
        return Response(CustomerSelfSerializer(request.user.customer).data)


class MyAlertsView(APIView):
    permission_classes = [IsCustomer]

    def get(self, request):
        refresh_pledge_statuses()
        alerts = [a for a in (build_alert(p) for p in request.user.customer.pledges.all()) if a]
        return Response(alerts)


class MyPledgeViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsCustomer]
    serializer_class = MyPledgeSerializer

    def get_queryset(self):
        refresh_pledge_statuses()
        return request_customer(self.request).pledges.prefetch_related("items", "payments")


class MyPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsCustomer]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        return Payment.objects.filter(pledge__customer=request_customer(self.request)).select_related("pledge", "pledge__customer")


class MyReceiptViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsCustomer]
    serializer_class = ReceiptSerializer

    def get_queryset(self):
        return Receipt.objects.filter(pledge__customer=request_customer(self.request)).select_related("pledge", "pledge__customer", "payment")


class MyFeedbackViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsCustomer]
    serializer_class = FeedbackSerializer

    def get_queryset(self):
        return Feedback.objects.filter(customer=request_customer(self.request))

    def perform_create(self, serializer):
        pledge = serializer.validated_data.get("pledge")
        customer = request_customer(self.request)
        if pledge and pledge.customer_id != customer.id:
            raise serializers.ValidationError({"detail": "Idhu ungal pledge illa."})
        serializer.save(customer=customer)


def request_customer(request):
    return request.user.customer


# ---------------------------------------------------------------- GEMINI AI
def _chat(request, system, prompt_fn, limit, search=False):
    msg = (request.data.get("message") or "").strip()[:limit]
    if not msg:
        return Response({"detail": "Kelvi type pannunga."}, status=400)
    try:
        reply = gemini.ask_gemini(system, request.data.get("history"), prompt_fn(msg), search=search)
    except gemini.AIError as e:
        return Response({"detail": str(e)}, status=503)
    return Response({"reply": reply})


class AdminAIChatView(APIView):
    permission_classes = [IsShopAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_admin"

    def post(self, request):
        return _chat(request, gemini.ADMIN_SYSTEM, gemini.admin_prompt, 1000, search=True)


class MyAIChatView(APIView):
    permission_classes = [IsCustomer]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_customer"

    def post(self, request):
        c = request.user.customer
        return _chat(request, gemini.CUSTOMER_SYSTEM, lambda m: gemini.customer_prompt(c, m), 500)


class SmsDraftView(APIView):
    permission_classes = [IsShopAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_admin"

    def post(self, request):
        p = get_object_or_404(Pledge.objects.select_related("customer"), pk=request.data.get("pledge"))
        kind = request.data.get("kind", "CUSTOM")
        try:
            draft = gemini.draft_sms(p, kind, str(request.data.get("note", "")))
        except gemini.AIError as e:
            return Response({"detail": str(e)}, status=503)
        return Response({"draft": draft})


class SendCustomSmsView(APIView):
    """AI draft-ah admin edit panni anuppa."""
    permission_classes = [IsShopAdmin]

    def post(self, request):
        p = get_object_or_404(Pledge.objects.select_related("customer"), pk=request.data.get("pledge"))
        msg = (request.data.get("message") or "").strip()[:300]
        if not msg:
            return Response({"detail": "Message kaali."}, status=400)
        phone = clean_phone(p.customer.mobile)
        status_, resp = ("FAILED", "Mobile number sari illa") if not phone else send_sms(phone, msg)
        log = SmsLog.objects.create(pledge=p, kind="CUSTOM", phone=phone, message=msg, status=status_, response=resp)
        return Response(SmsLogSerializer(log).data)
