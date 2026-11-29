/*
 * Utilidades generales de la interfaz del Mini ERP.
 */

document.addEventListener('DOMContentLoaded', function () {
    // Cierra automáticamente los mensajes/alertas después de unos segundos.
    var alertas = document.querySelectorAll('.alerta');
    alertas.forEach(function (alerta) {
        setTimeout(function () {
            alerta.style.transition = 'opacity 0.4s ease';
            alerta.style.opacity = '0';
            setTimeout(function () { alerta.remove(); }, 400);
        }, 5000);
    });

    // Menú lateral en celulares y tablets (se abre con "Más" o con el botón ☰)
    var barraLateral = document.querySelector('.barra-lateral');
    var overlay = document.getElementById('overlay-sidebar');

    function abrirMenu() {
        if (!barraLateral) return;
        barraLateral.classList.add('barra-lateral--abierta');
        if (overlay) overlay.classList.add('activo');
        document.body.classList.add('menu-abierto');
    }
    function cerrarMenu() {
        if (!barraLateral) return;
        barraLateral.classList.remove('barra-lateral--abierta');
        if (overlay) overlay.classList.remove('activo');
        document.body.classList.remove('menu-abierto');
    }
    document.querySelectorAll('[data-abrir-menu]').forEach(function (boton) {
        boton.addEventListener('click', function () {
            barraLateral.classList.contains('barra-lateral--abierta') ? cerrarMenu() : abrirMenu();
        });
    });
    document.querySelectorAll('[data-cerrar-menu]').forEach(function (el) {
        el.addEventListener('click', cerrarMenu);
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') cerrarMenu();
    });
    // Al elegir una opción del menú, se cierra (como en las apps)
    if (barraLateral) {
        barraLateral.querySelectorAll('a').forEach(function (enlace) {
            enlace.addEventListener('click', cerrarMenu);
        });
    }

    // Adaptabilidad de tablas para vista móvil (inyecta data-labels)
    var tablas = document.querySelectorAll('.tabla-datos');
    tablas.forEach(function(tabla) {
        var headers = Array.from(tabla.querySelectorAll('thead th')).map(th => th.innerText);
        var filas = tabla.querySelectorAll('tbody tr');
        filas.forEach(function(fila) {
            var celdas = fila.querySelectorAll('td');
            celdas.forEach(function(celda, indice) {
                if(headers[indice] && !celda.classList.contains('tabla-vacia')) {
                    celda.setAttribute('data-label', headers[indice]);
                }
            });
        });
    });
});

/** Lee el valor de una cookie por su nombre (usado para el token CSRF). */
function obtenerCookie(nombre) {
    var valorCookie = null;
    if (document.cookie && document.cookie !== '') {
        var cookies = document.cookie.split(';');
        for (var i = 0; i < cookies.length; i++) {
            var cookie = cookies[i].trim();
            if (cookie.substring(0, nombre.length + 1) === (nombre + '=')) {
                valorCookie = decodeURIComponent(cookie.substring(nombre.length + 1));
                break;
            }
        }
    }
    return valorCookie;
}

/** Formatea un número como moneda en Soles, igual que el resto del sistema: S/ 1 234,56 */
function formatearMoneda(valor) {
    var partes = Number(valor || 0).toFixed(2).split('.');
    partes[0] = partes[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return 'S/ ' + partes.join(',');
}

// App instalable: registra el service worker (necesita https o localhost)
if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
        navigator.serviceWorker.register('/sw.js').catch(function () { /* sin soporte: el sistema funciona igual */ });
    });
}

// Celulares: abrir/cerrar la ficha completa de una fila compacta (▾)
document.addEventListener('click', function (e) {
    var resumen = e.target.closest('.fila-resumen');
    if (!resumen || e.target.closest('a')) return;
    var fila = resumen.closest('tr');
    var abierta = fila.classList.toggle('fila--abierta');
    var boton = resumen.querySelector('.fila-resumen__abrir');
    if (boton) boton.setAttribute('aria-expanded', abierta ? 'true' : 'false');
});
