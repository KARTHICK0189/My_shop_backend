import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
DEBUG = os.getenv("DEBUG", "True") == "True"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "shop",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "adagu_kadai.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

WSGI_APPLICATION = "adagu_kadai.wsgi.application"

# DATABASES = {
#     # "default": {
#     #     "ENGINE": "django.db.backends.mysql",
#     #     "NAME": os.getenv("DB_NAME", "adagu_kadai_db"),
#     #     "USER": os.getenv("DB_USER", "root"),
#     #     "PASSWORD": os.getenv("DB_PASSWORD", ""),
#     #     "HOST": os.getenv("DB_HOST", "127.0.0.1"),
#     #     "PORT": os.getenv("DB_PORT", "3306"),
#     #     "OPTIONS": {"charset": "utf8mb4"},
#     # }
    
# }


DATABASES = {
    "default": dj_database_url.config(
        conn_max_age=600
    )
}


AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_THROTTLE_RATES": {"ai_admin": "200/hour", "ai_customer": "30/hour"},
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,https://my-shop-seven-vert.vercel.app"
    ).split(",")
    if o.strip()
]

# Due date-ku evlo naal munnadi warning kaattanum
ALERT_DAYS = int(os.getenv("ALERT_DAYS", "7"))

# ---- SMS (due date mudinja customer-ku auto SMS) ----
SMS_PROVIDER = os.getenv("SMS_PROVIDER", "console")  # console = test mattum | fast2sms = real SMS
FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "")
SMS_AUTO = os.getenv("SMS_AUTO", "True") == "True"  # runserver odumbodhu daily auto scheduler
SMS_HOUR = int(os.getenv("SMS_HOUR", "9"))  # dhinamum mani (24h)
SMS_REPEAT_DAYS = int(os.getenv("SMS_REPEAT_DAYS", "7"))  # overdue-na ethana naal-ku oru thadava

# ---- Gemini AI (admin chatbot, customer chatbot, SMS draft) ----
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")  # aistudio.google.com/apikey
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_SEARCH = os.getenv("GEMINI_SEARCH", "True") == "True"  # True = admin chat live Google Search use pannum (extra cost)
