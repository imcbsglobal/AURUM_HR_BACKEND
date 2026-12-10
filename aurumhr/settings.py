"""
Django settings for the AURUM HR backend.

Values that differ between machines (secret key, allowed hosts, Google client id)
are read from the environment, with a .env file supported for local development.
"""
import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

try:  # optional dependency, installed via requirements.txt
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / '.env')
except ImportError:  # pragma: no cover - dotenv is part of requirements
    pass


def env_list(name, default=''):
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(',') if item.strip()]


def env_bool(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-aurum-hr-local-development-key-change-me',
)

DEBUG = env_bool('DJANGO_DEBUG', True)

ALLOWED_HOSTS = env_list(
    'DJANGO_ALLOWED_HOSTS',
    'localhost,127.0.0.1,aurumhr.imcbs.com,www.aurumhr.imcbs.com,dentalhr.in,www.dentalhr.in',
)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'rest_framework',
    'rest_framework.authtoken',
    'authentication',
    'candidates',
    'clinics',
    'applications',
    'licensing',
]

LICENSE_API_URL = os.environ.get(
    'LICENSE_API_URL',
    'https://activate.imcbs.com/mobileapp/api/project/customdev/',
).strip()
LICENSE_API_TIMEOUT = float(os.environ.get('LICENSE_API_TIMEOUT', '8'))
LICENSE_CUSTOMER_NAME = os.environ.get('LICENSE_CUSTOMER_NAME', 'Aurum').strip()
LICENSE_CLIENT_ID = os.environ.get(
    'LICENSE_CLIENT_ID', 'hiringaurum@gmail.com'
).strip()

R2_BUCKET = os.environ.get('CLOUDFLARE_R2_BUCKET', '').strip()
R2_ENDPOINT = os.environ.get('CLOUDFLARE_R2_BUCKET_ENDPOINT', '').strip()
R2_ACCESS_KEY = os.environ.get('CLOUDFLARE_R2_ACCESS_KEY', '').strip()
R2_SECRET_KEY = os.environ.get('CLOUDFLARE_R2_SECRET_KEY', '').strip()
R2_PUBLIC_URL = os.environ.get('CLOUDFLARE_R2_PUBLIC_URL', '').strip().rstrip('/')
R2_ENABLED = all((R2_BUCKET, R2_ENDPOINT, R2_ACCESS_KEY, R2_SECRET_KEY, R2_PUBLIC_URL))
if not R2_ENABLED:
    raise ImproperlyConfigured(
        'Cloudflare R2 storage is required. Configure CLOUDFLARE_R2_BUCKET, '
        'CLOUDFLARE_R2_PUBLIC_URL, CLOUDFLARE_R2_BUCKET_ENDPOINT, '
        'CLOUDFLARE_R2_ACCESS_KEY, and CLOUDFLARE_R2_SECRET_KEY.'
    )
INSTALLED_APPS.append('storages')

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'aurumhr.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'aurumhr.wsgi.application'
ASGI_APPLICATION = 'aurumhr.asgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('POSTGRES_DB', 'AURUM_HR'),
        'USER': os.environ.get('POSTGRES_USER', 'postgres'),
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', 'info@imc'),
        'HOST': os.environ.get('POSTGRES_HOST', '187.127.132.174'),
        'PORT': os.environ.get('POSTGRES_PORT', '5432'),
        'CONN_MAX_AGE': 60,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTH_USER_MODEL = 'authentication.User'

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': R2_BUCKET,
            'endpoint_url': R2_ENDPOINT,
            'access_key': R2_ACCESS_KEY,
            'secret_key': R2_SECRET_KEY,
            'region_name': 'auto',
            'custom_domain': R2_PUBLIC_URL.removeprefix('https://').removeprefix('http://'),
            'querystring_auth': False,
            'file_overwrite': False,
        },
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------- API / CORS

CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:5173,http://127.0.0.1:5173',
)
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.AllowAny',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ] + (['rest_framework.renderers.BrowsableAPIRenderer'] if DEBUG else []),
    'DEFAULT_THROTTLE_RATES': {
        'login': '20/min',
        'google': '30/min',
    },
}

# ------------------------------------------------------------ Google sign-in

# Public OAuth client id issued by Google Cloud. The frontend uses the same value
# as VITE_GOOGLE_CLIENT_ID when it renders the Google button.
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '').strip()

# Roles that are allowed to use Google sign-in. The operations console keeps the
# Django username/password login (superuser `suser`).
GOOGLE_LOGIN_ROLES = ('clinic', 'candidate')

AURUM = {
    'STAFF_ROLE_LABEL': 'AURUM operations',
    'GOOGLE_ENABLED': bool(GOOGLE_CLIENT_ID),
}
