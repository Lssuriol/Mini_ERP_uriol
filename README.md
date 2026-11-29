<div align="center">
  <h1>Mini ERP - Punto de Venta & Facturación Electrónica</h1>
  <p><strong>Sistema integral de control de inventario, ventas y facturación electrónica para minimarkets y retail.</strong></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.10+-blue.svg" alt="Python" />
    <img src="https://img.shields.io/badge/Django-5.0-092E20.svg?logo=django" alt="Django" />
    <img src="https://img.shields.io/badge/Estado-Producci%C3%B3n-success" alt="Estado" />
  </p>
</div>

---

## 📖 Descripción del Proyecto
**Mini ERP** es un sistema web robusto y de alto rendimiento desarrollado en **Django**, pensado para pequeñas y medianas empresas (minimarkets, distribuidoras, retail) que necesitan un ERP simple. Cada empresa cliente tiene su propia instalación y personaliza su nombre, RUC, logo y datos de contacto desde el propio sistema.
Permite administrar un catálogo de productos, controlar stock en tiempo real mediante transacciones atómicas, registrar ventas a través de un Punto de Venta (POS) intuitivo y emitir comprobantes electrónicos válidos (SUNAT).

## ✨ Características Principales
- **📦 Control de Inventario en Tiempo Real**: Prevención de condiciones de carrera mediante bloqueos de fila (`select_for_update`) y trazabilidad completa de entradas/salidas.
- **🏷️ Gestión por Lotes y Vencimientos (FIFO)**: Trazabilidad por número de lote, descargo automático bajo la regla *First In, First Out* y un dashboard dedicado para el control de productos próximos a vencer o caducados.
- **📷 Escaneo de Códigos de Barras Inteligente**: Uso de lectores láser o cámara web integrada para registrar productos en el POS y Almacén, optimizado para evitar lecturas falsas (ruido).
- **💻 Punto de Venta (POS) Dinámico**: Interfaz asíncrona (AJAX) ultra rápida para la búsqueda y selección de productos sin recargar la página.
- **🧾 Facturación Electrónica**: Integración nativa con proveedores de facturación (PSE/OSE) y envío automático de comprobantes PDF/XML por correo electrónico mediante la API de Brevo.
- **🔐 Gestión de Roles y Permisos**: Roles predefinidos (`Administrador`, `Cajero`, `Inventario`) con control estricto de acceso a vistas mediante decoradores personalizados.
- **🧩 Inventario Adaptable al Rubro**: Al elegir el tipo de negocio (minimarket, ropa/disfraces, ferretería o comercio general) se activan solo los módulos que aplican: lotes y vencimientos, variantes de producto (talla, color, medida…) y autocompletado de alimentos por código de barras. Incluye creación de varias variantes en un solo paso, códigos internos automáticos para productos sin código de barras, unidades de medida y categorías sugeridas por rubro.
- **🏢 Marca Personalizable por Empresa**: Nombre comercial, razón social, RUC, dirección, eslogan, logo y nombre del sistema editables desde *Administración → Datos de la empresa*, sin tocar código. Se reflejan en la interfaz, el login, los tickets y los correos de comprobantes.
- **📊 Analítica y Reportes (Dashboard)**: Métricas clave de rendimiento (KPIs), estimación de ganancias, y gráficos dinámicos de tendencias históricas de ventas utilizando Chart.js.

## 🏗️ Arquitectura y Tecnologías
- **Backend:** Python 3.10+, Django 5.x
- **Frontend:** Vanilla JavaScript (ES6), HTML5, CSS3 Nativo (Variables CSS, Flexbox/Grid)
- **Base de Datos:** SQLite (Desarrollo) / PostgreSQL (Producción recomendada)
- **Despliegue de Estáticos:** WhiteNoise
- **Integraciones:** Nubefact (SUNAT API), Brevo (Mailing), APIS.net.pe (Consultas DNI/RUC)

---

## 🔌 Integraciones y APIs Externas

Este sistema hace uso de diversas plataformas y APIs de terceros para funcionar eficientemente y automatizar procesos:

* **Supabase (PostgreSQL):** Base de datos relacional principal en producción.
* **Supabase Storage (API S3):** Almacenamiento en la nube (Object Storage) para guardar y distribuir las imágenes de los productos del catálogo.
* **APIs Perú (dniruc.apisperu.com):** Servicio para consultar automáticamente los datos de clientes ingresando su número de DNI o RUC desde el Punto de Venta.
* **Open Food Facts API:** Integración para autocompletar instantáneamente el nombre y fotografía de productos nuevos al escanear su código de barras en el módulo de Almacén.
* **NubeFact:** API de facturación electrónica para enviar los comprobantes emitidos (Boletas/Facturas) a SUNAT de manera automática.
* **Brevo (anteriormente Sendinblue):** Servidor SMTP transaccional para el envío de comprobantes electrónicos a los correos de los clientes.

---

## 🚀 Guía de Instalación (Entorno de Desarrollo)

### 1. Clonar el repositorio y preparar el entorno
```bash
git clone https://github.com/Lssuriol/Mini_ERP_uriol.git
cd Mini_ERP_uriol
python -m venv venv
```

### 2. Activar el entorno virtual
- **Windows:** `venv\Scripts\activate`
- **Linux/Mac:** `source venv/bin/activate`

### 3. Instalar dependencias
```bash
pip install -r requirements.txt
```

### 4. Configurar Variables de Entorno
Copia el archivo de ejemplo para crear tus configuraciones locales:
```bash
cp .env.example .env
```
Abre `.env` y configura los siguientes valores esenciales:
| Variable | Descripción |
|----------|-------------|
| `DJANGO_DEBUG` | `True` para desarrollo, `False` para producción. |
| `DJANGO_SECRET_KEY` | Llave criptográfica secreta de Django. |
| `DATABASE_URL` | *(Opcional)* URL de conexión a PostgreSQL/Supabase. Si no se define, se usa SQLite. |
| `SUPABASE_STORAGE_BUCKET_NAME` | *(Opcional)* Nombre del bucket en Supabase Storage (o AWS S3) para guardar imágenes de productos. Si no se define, se usa almacenamiento local. |
| `SUPABASE_S3_ENDPOINT_URL` | *(Opcional)* URL de conexión a S3 de Supabase. |
| `SUPABASE_S3_ACCESS_KEY_ID` | *(Opcional)* Access Key ID de Supabase S3. |
| `SUPABASE_S3_SECRET_ACCESS_KEY` | *(Opcional)* Secret Key de Supabase S3. |
| `BREVO_API_KEY` | Credencial para el envío de correos. |
| `NUBEFACT_URL` | RUTA de la cuenta de Nubefact (es única por cuenta; se copia del panel de Nubefact). |
| `NUBEFACT_TOKEN` | Token para emisión de comprobantes a SUNAT. Si está vacío, el envío se **simula**. |
| `SERIE_BOLETA`, `SERIE_FACTURA` | Series de comprobantes. En pruebas `BBB1` / `FFF1`; en producción `B001` / `F001` (o la siguiente libre). La numeración es por serie y empieza en 1. |
| `SERIE_NOTA_CREDITO_BOLETA`, `SERIE_NOTA_CREDITO_FACTURA` | *(Opcional)* Series de las notas de crédito que anulan boletas (empieza con B) y facturas (empieza con F). Vacío = la misma serie del comprobante anulado. |
| `NOMBRE_EMPRESA`, `RUC_EMPRESA`, `DIRECCION_EMPRESA`, `NOMBRE_SISTEMA` | Datos **iniciales** de la empresa. Solo se usan la primera vez que arranca el sistema; después se editan desde la interfaz. |

### 5. Migraciones y Datos Semilla
Prepara la base de datos y carga los datos de prueba (categorías, productos y usuarios):
```bash
python manage.py migrate
python seed.py
```

### 6. Iniciar Servidor
```bash
python manage.py runserver
```
La aplicación estará disponible en `http://127.0.0.1:8000/`.

---

## 🧑‍💻 Usuarios por Defecto (Creados por `seed.py`)
Para pruebas iniciales, puedes usar las siguientes credenciales (se recomienda cambiarlas inmediatamente en producción):
| Usuario | Contraseña | Rol | Accesos |
|---|---|---|---|
| `admin` | `Admin12345` | Administrador | Acceso total al ERP. El administrador puede crear los demás cajeros y encargados desde la interfaz. |

---

## 🏢 Uso para Varias Empresas (Modelo de Instalación por Cliente)

El sistema se distribuye con el modelo **una instalación por cliente** (*single-tenant*): todas las empresas usan el mismo código, pero cada una tiene su propia base de datos, su propio `.env` y su propio dominio (por ejemplo `empresa-a.tudominio.com`, `empresa-b.tudominio.com`). Así los datos de ventas, inventario y facturación de cada empresa quedan totalmente aislados.

### Alta de una nueva empresa cliente
1. Desplegar este mismo repositorio en un nuevo servicio (Render, VPS, etc.).
2. Crear una base de datos nueva para el cliente (por ejemplo, un proyecto nuevo en Supabase) y su bucket de imágenes.
3. Configurar su `.env`: `DATABASE_URL`, `DJANGO_SECRET_KEY` propia, `DJANGO_ALLOWED_HOSTS`, credenciales de Nubefact, series de comprobantes (`SERIE_BOLETA`, `SERIE_FACTURA`), Brevo y los datos iniciales de la empresa.
4. Ejecutar `python manage.py migrate` y `python seed.py`.
5. Ingresar como administrador y completar **Configuración → Datos de la empresa** (razón social, nombre comercial, RUC, dirección, teléfono, correo, eslogan, logo, rubro, comprobantes, formas de pago y colores).
6. Cuando el cliente quiera emitir comprobantes reales, seguir la [guía de facturación electrónica](docs/facturacion_electronica_sunat.pdf).

### Actualizaciones
Las mejoras se publican en este repositorio y cada instalación se actualiza con `git pull` (o un redeploy) seguido de `python manage.py migrate`.

---

## 🧾 Boletas y Facturas con Validez Legal (SUNAT)

Una instalación nueva emite en **modo de prueba**: con la cuenta demo de Nubefact, los PDF dicen «SIN VALOR LEGAL» y nada llega a SUNAT. Para activar los comprobantes reales hay una guía paso a paso pensada para entregar al cliente:

📄 **[docs/facturacion_electronica_sunat.pdf](docs/facturacion_electronica_sunat.pdf)** (fuente editable: [docs/facturacion_electronica_sunat.html](docs/facturacion_electronica_sunat.html))

Dentro del sistema, el administrador la abre desde **Mi perfil → Ayuda**. Ahí mismo todos los usuarios tienen el **Manual de uso** del sistema (`/configuracion/ayuda/manual/`, plantilla `templates/nucleo/manual.html`): si agregas o cambias una función, actualiza también el manual.

Incluye qué comprobantes corresponden según el régimen (sin RUC, Nuevo RUS, RMT, RER, General), la obligación vigente desde el 1 de junio de 2026 (R.S. N.° 000075-2026/SUNAT), la autorización de Nubefact con Clave SOL, el pase a producción, la configuración del sistema, casos especiales (negocio nuevo, ya emitía en otro sistema, varios locales, IGV exonerado, anulaciones, caídas de internet) y errores frecuentes.

Resumen para quien instala:
1. El cliente autoriza a Nubefact en SUNAT con su Clave SOL y pide el **pase a producción** (no tiene vuelta atrás).
2. En el `.env`: `NUBEFACT_URL` y `NUBEFACT_TOKEN` de producción, y series nuevas (`SERIE_BOLETA=B001`, `SERIE_FACTURA=F001`). Reiniciar.
3. En **Configuración → Datos de la empresa**: datos idénticos a la ficha RUC, comprobantes según su régimen y «Enviar boletas y facturas a SUNAT automáticamente» activado.
4. Borrar las ventas de prueba o empezar con una base limpia, y verificar la primera venta real (estado *Aceptada* en **Boletas y facturas**).

**IGV por producto y tasa del negocio:**
- Cada producto tiene su **IGV**: *Con IGV* (lo normal), *Exonerado* o *Inafecto*. Se envía a Nubefact como `tipo_de_igv` 1, 8 o 9, y el ticket separa *Op. gravada*, *Op. exonerada* y *Op. inafecta*.
- La **tasa de IGV** se elige en **Configuración → Datos de la empresa**: 18 % (general) o 10 % (restaurantes y hoteles MYPE, Ley 31556). Cada venta guarda la tasa y la afectación de sus productos, así que cambiarlas después no altera las ventas ya hechas. (La variable `IGV_PORCENTAJE` del `.env` ya no se usa.)
- Los totales de la venta, el ticket, el correo y el envío a Nubefact salen del mismo cálculo (`caja/impuestos.py`).

**Anulaciones:**
- Al anular una venta cuya boleta o factura ya fue **aceptada**, el sistema emite sola una **nota de crédito** (tipo 01, «anulación de la operación») por el total y guarda su estado y sus enlaces (PDF, XML, CDR). Se ve en el detalle de la venta.
- Si no hay internet, la venta queda anulada igual y la nota queda pendiente con el botón **«Reintentar anulación en SUNAT»**. El reintento usa el mismo número, así que no se duplica.
- Si el comprobante había quedado *Pendiente* o con *Error*, antes de anular se pregunta a Nubefact si en realidad sí llegó. Si nunca llegó, no se emite nota y ya no se vuelve a enviar.
- Serie de la nota: por defecto la misma del comprobante (`B001`, `F001`…). Si Nubefact exige una serie propia para notas de crédito, defínela con `SERIE_NOTA_CREDITO_BOLETA` (debe empezar con **B**) y `SERIE_NOTA_CREDITO_FACTURA` (debe empezar con **F**), por ejemplo `BC01` y `FC01`.

**Limitaciones actuales:**
- No hay comunicación de baja ni notas de crédito parciales (devolver solo algunos productos): la anulación siempre es por el total.
- No se manejan ventas gratuitas (bonificaciones), exportaciones, percepciones ni detracciones.

Para regenerar el PDF después de editar el HTML (Windows):
```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --no-pdf-header-footer --print-to-pdf="$PWD\docs\facturacion_electronica_sunat.pdf" "file:///$($PWD -replace '\\','/')/docs/facturacion_electronica_sunat.html"
```

---

## 🛠️ Notas Técnicas para Desarrolladores
- **Buscador de productos reutilizable:** la caja y *Ingresos y salidas* comparten un buscador con orden por parecido, teclado y caché. Ver [docs/buscador_productos.md](docs/buscador_productos.md) para usarlo en otros proyectos.
- **Transacciones Atómicas:** El registro de ventas en `caja.servicios.procesar_venta()` se encuentra bajo un decorador `@transaction.atomic`. Esto garantiza que si la validación de inventario falla o la conexión se interrumpe, el comprobante, el detalle y el movimiento de inventario se reviertan de forma íntegra.
- **Consultas Optimizadas (N+1):** Se hace un uso intensivo de `select_related()` y `prefetch_related()` en las vistas de reportes y consultas al POS, reduciendo la carga de la base de datos drásticamente. Las agregaciones (`Sum`, `Count`) se resuelven a nivel de motor de BD.
- **Datos de la Empresa:** El modelo `nucleo.Empresa` es un registro único (singleton). Se obtiene con `Empresa.actual()` y el context processor `nucleo.context_processors.datos_globales` lo expone a todos los templates como `empresa`, `nombre_empresa`, `razon_social_empresa`, `ruc_empresa`, `direccion_empresa` y `nombre_sistema`. No escribas nombres de empresa fijos en el código.
- **Validación de Identidad:** El sistema se comunica de forma asíncrona para autocompletar la razón social o nombre de clientes consultando los padrones usando RUC/DNI.

---

## 📦 Puesta en Producción
Para desplegar este proyecto en un servidor en la nube (AWS, DigitalOcean, VPS, etc.):
1. Cambiar `DJANGO_DEBUG=False`.
2. Asignar los dominios autorizados en `DJANGO_ALLOWED_HOSTS`.
3. Ejecutar `python manage.py collectstatic` para procesar estáticos.
4. Cambiar el motor de BD a PostgreSQL o MySQL.
5. Utilizar Gunicorn u otro servidor WSGI para levantar la aplicación, en conjunto con un proxy inverso como Nginx.
