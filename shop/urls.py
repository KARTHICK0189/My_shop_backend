from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views as v

router = DefaultRouter()
router.register("admin/customers", v.CustomerViewSet, basename="admin-customers")
router.register("admin/pledges", v.PledgeViewSet, basename="admin-pledges")
router.register("admin/payments", v.PaymentViewSet, basename="admin-payments")
router.register("admin/receipts", v.ReceiptViewSet, basename="admin-receipts")
router.register("admin/employees", v.EmployeeViewSet, basename="admin-employees")
router.register("admin/items", v.ItemMasterViewSet, basename="admin-items")
router.register("admin/interest-slabs", v.InterestSlabViewSet, basename="admin-slabs")
router.register("admin/sms-log", v.SmsLogViewSet, basename="admin-sms")
router.register("admin/feedback", v.AdminFeedbackViewSet, basename="admin-feedback")
router.register("me/pledges", v.MyPledgeViewSet, basename="my-pledges")
router.register("me/payments", v.MyPaymentViewSet, basename="my-payments")
router.register("me/receipts", v.MyReceiptViewSet, basename="my-receipts")
router.register("me/feedback", v.MyFeedbackViewSet, basename="my-feedback")

urlpatterns = [
    path("auth/admin-login/", v.AdminLoginView.as_view()),
    path("auth/customer-login/", v.CustomerLoginView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("admin/dashboard/", v.DashboardView.as_view()),
    path("admin/due-alerts/", v.DueAlertsView.as_view()),
    path("admin/reports/", v.ReportsView.as_view()),
    path("admin/shop/", v.ShopView.as_view()),
    path("admin/send-due-sms/", v.SendDueSmsView.as_view()),
    path("admin/backup/", v.BackupView.as_view()),
    path("admin/ai/chat/", v.AdminAIChatView.as_view()),
    path("admin/ai/sms-draft/", v.SmsDraftView.as_view()),
    path("admin/send-sms/", v.SendCustomSmsView.as_view()),
    path("me/ai/chat/", v.MyAIChatView.as_view()),
    path("me/profile/", v.MyProfileView.as_view()),
    path("me/alerts/", v.MyAlertsView.as_view()),
    path("", include(router.urls)),
]
