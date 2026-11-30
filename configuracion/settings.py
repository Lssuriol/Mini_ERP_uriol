"""
Configuración principal del proyecto Mini ERP.

Este archivo centraliza la configuración de Django para los 5 módulos
de la aplicación: usuarios, almacen, caja, reportes y nucleo.
"""

from pathlib import Path
from decouple import config, Csv
import dj_database_url

# ---------------------------------------------------------------------------
# Rutas base del proyecto
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Seguridad
# ---------------------------------------------------------------------------
SECRET_KEY = config('DJANGO_SECRET_KEY', default='django-insecure-cambiar-esta-clave-en-produccion')

DEBUG = config('DJANGO_DEBUG', default=True, cast=bool)

def _solo_dominio(valor):
    """Acepta 'https://midominio.com/' por error y lo deja como 'midominio.com'."""
    valor = valor.strip()
    for prefijo in ('https://', 'http://'):
        if valor.lower().startswith(prefijo):
            valor = valor[len(prefijo):]
    return valor.split('/')[0]


ALLOWED_HOSTS = [_solo_dominio(h) for h in config('DJANGO_ALLOWED_HOSTS', default='127.0.0.1,localhost', cast=Csv()) if h.strip()]

# Render informa el dominio del servicio (ej. caluerp.onrender.com): se acepta siempre
RENDER_EXTERNAL_HOSTNAME = config('RENDER_EXTERNAL_HOSTNAME', default='')
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# Detrás de Render (u otro proxy) la conexión llega como http aunque el usuario use https
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Formularios enviados desde https://<dominio>: sin esto, el ingreso al sistema falla con "La página caducó"
CSRF_TRUSTED_ORIGINS = [
    f'https://{h.lstrip(".")}' for h in ALLOWED_HOSTS
    if h not in ('*', 'localhost', '127.0.0.1') and not h.startswith('*')
]

# ---------------------------------------------------------------------------
# Aplicaciones instaladas
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Aplicaciones propias del Mini ERP (orden de dependencia)
    'nucleo.apps.NucleoConfig',
    'usuarios.apps.UsuariosConfig',
    'almacen.apps.AlmacenConfig',
    'caja.apps.CajaConfig',
    'facturacion.apps.FacturacionConfig',
    'reportes.apps.ReportesConfig',
]

# ---------------------------------------------------------------------------
# Facturación Electrónica (Nubefact)
# ---------------------------------------------------------------------------
NUBEFACT_URL = config('NUBEFACT_URL', default='https://api.nubefact.com/api/v1/fe/comprobantes')
NUBEFACT_TOKEN = config('NUBEFACT_TOKEN', default='')

APIPERU_TOKEN = config('APIPERU_TOKEN', default='')

SERIE_BOLETA = config('SERIE_BOLETA', default='B001')
SERIE_FACTURA = config('SERIE_FACTURA', default='F001')
# Series de las notas de crédito (anulaciones). Vacío = la misma serie del comprobante anulado.
SERIE_NOTA_CREDITO_BOLETA = config('SERIE_NOTA_CREDITO_BOLETA', default='')
SERIE_NOTA_CREDITO_FACTURA = config('SERIE_NOTA_CREDITO_FACTURA', default='')

# ---------------------------------------------------------------------------
# Envío de correos electrónicos (Brevo API)
# ---------------------------------------------------------------------------
BREVO_API_KEY = config('BREVO_API_KEY', default='')
BREVO_SENDER_EMAIL = config('BREVO_SENDER_EMAIL', default='facturacion@empresa.com')
BREVO_SENDER_NAME = config('BREVO_SENDER_NAME', default='')  # ya no se usa: el remitente es el nombre de la empresa
# Dirección pública del sistema (ej. https://ventas.miempresa.com). Se usa para mostrar el logo en los correos
URL_SITIO = config('URL_SITIO', default='')

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # Sirve archivos estáticos en producción
    'nucleo.errores.PaginasDeError',  # Modo mantenimiento y página para el error 405
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'configuracion.urls'

# Página propia cuando un formulario caduca (protección CSRF)
CSRF_FAILURE_VIEW = 'nucleo.errores.error_csrf'
# True mientras se actualiza el sistema: todos ven la página de mantenimiento
MODO_MANTENIMIENTO = config('MODO_MANTENIMIENTO', default=False, cast=bool)

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'nucleo.context_processors.datos_globales',
            ],
        },
    },
]

WSGI_APPLICATION = 'configuracion.wsgi.application'

# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------
DATABASE_URL = config('DATABASE_URL', default=None)

if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(DATABASE_URL, conn_max_age=600, ssl_require=True)
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# ---------------------------------------------------------------------------
# Modelo de usuario personalizado (con roles)
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = 'usuarios.Usuario'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LOGIN_URL = 'usuarios:iniciar_sesion'
LOGIN_REDIRECT_URL = 'reportes:panel_principal'
LOGOUT_REDIRECT_URL = 'usuarios:iniciar_sesion'

# ---------------------------------------------------------------------------
# Internacionalización
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Archivos estáticos (CSS, JS) - servidos con WhiteNoise en producción
# ---------------------------------------------------------------------------
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ---------------------------------------------------------------------------
# Configuración opcional de Supabase Storage (S3 API)
# Si SUPABASE_STORAGE_BUCKET_NAME está definido, reemplaza el storage local.
# ---------------------------------------------------------------------------
SUPABASE_BUCKET = config('SUPABASE_STORAGE_BUCKET_NAME', default=None)

if SUPABASE_BUCKET:
    AWS_STORAGE_BUCKET_NAME = SUPABASE_BUCKET
    AWS_S3_ENDPOINT_URL = config('SUPABASE_S3_ENDPOINT_URL')
    AWS_ACCESS_KEY_ID = config('SUPABASE_S3_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = config('SUPABASE_S3_SECRET_ACCESS_KEY')
    AWS_S3_REGION_NAME = config('SUPABASE_S3_REGION_NAME', default='us-east-1')
    AWS_DEFAULT_ACL = 'public-read'
    AWS_S3_FILE_OVERWRITE = False
    
    # Desactivar URLs firmadas para que use URLs públicas directas
    AWS_QUERYSTRING_AUTH = False
    
    # Construir el dominio personalizado para la URL pública nativa de Supabase
    # Supabase S3 endpoint es: https://<ref>.supabase.co/storage/v1/s3
    # La URL pública es: https://<ref>.supabase.co/storage/v1/object/public/<bucket>
    endpoint_domain = AWS_S3_ENDPOINT_URL.replace('https://', '').replace('/s3', '')
    AWS_S3_CUSTOM_DOMAIN = f"{endpoint_domain}/object/public/{SUPABASE_BUCKET}"
    
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
    }

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Valores iniciales de la empresa. Solo se usan la primera vez que arranca
# el sistema; luego se editan desde 'Administración > Datos de la empresa'.
# ---------------------------------------------------------------------------
NOMBRE_SISTEMA = config('NOMBRE_SISTEMA', default='Mini ERP')
NOMBRE_EMPRESA = config('NOMBRE_EMPRESA', default='Mi Empresa S.A.C.')
RUC_EMPRESA = config('RUC_EMPRESA', default='00000000000')
DIRECCION_EMPRESA = config('DIRECCION_EMPRESA', default='')
# Súbelo cada vez que cambien los CSS/JS para que los navegadores carguen la versión nueva
VERSION_ESTATICOS = '27'

# ---------------------------------------------------------------------------
# Soporte técnico: datos de quien instala y mantiene el sistema.
# Se muestran en Mi perfil, el manual, la pantalla de ingreso y las páginas de error.
# Si están vacíos, no se muestra nada.
# ---------------------------------------------------------------------------
SOPORTE_NOMBRE = config('SOPORTE_NOMBRE', default='')
SOPORTE_WHATSAPP = config('SOPORTE_WHATSAPP', default='')  # celular, ej.: 987654321 o 51987654321
SOPORTE_EMAIL = config('SOPORTE_EMAIL', default='')
SOPORTE_HORARIO = config('SOPORTE_HORARIO', default='')  # ej.: Lunes a sábado, 8 a. m. a 8 p. m.
STOCK_MINIMO_ALERTA = config('STOCK_MINIMO_ALERTA', default=5, cast=int)
