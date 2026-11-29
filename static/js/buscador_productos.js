/*
 * Buscador de productos reutilizable (caja e Ingresos y salidas).
 *
 * - Muestra primero lo que más se parece a lo escrito (el orden lo da el servidor).
 * - Espera muy poco mientras se escribe, cancela búsquedas viejas y guarda
 *   los resultados ya pedidos para que todo se sienta instantáneo.
 * - Se usa con el mouse o con el teclado: flechas, Enter y Esc.
 *
 * Uso:
 *   crearBuscadorProductos({
 *       campo: inputDeTexto,
 *       contenedor: divDeResultados,
 *       url: '/ruta/de/busqueda/',
 *       alElegir: function (producto) { ... },
 *       mostrarPrecio: true,          // opcional
 *       enterDirecto: true,           // Enter agrega el código exacto o el único resultado
 *       textoSinResultados: '...'     // opcional
 *   });
 */

function escaparHtml(texto) {
    return String(texto == null ? '' : texto).replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
}

// Resalta las partes del texto que coinciden con lo escrito
function resaltarCoincidencias(texto, termino) {
    var seguro = escaparHtml(texto);
    var palabras = String(termino || '').split(/\s+/).filter(Boolean).map(function (p) {
        return escaparHtml(p).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    });
    if (!palabras.length) return seguro;
    return seguro.replace(new RegExp('(' + palabras.join('|') + ')', 'gi'), '<mark>$1</mark>');
}

function crearBuscadorProductos(opciones) {
    var campo = opciones.campo;
    var contenedor = opciones.contenedor;
    if (!campo || !contenedor) return null;

    var cache = {};
    var resultadosActuales = [];
    var terminoActual = null;
    var indiceSeleccionado = -1;
    var peticionEnCurso = null;
    var temporizador = null;

    campo.setAttribute('autocomplete', 'off');
    campo.setAttribute('role', 'combobox');
    if (contenedor.id) campo.setAttribute('aria-controls', contenedor.id);
    contenedor.setAttribute('role', 'listbox');
    contenedor.classList.add('pos-resultados');

    function formatearPrecio(valor) {
        if (typeof formatearMoneda === 'function') return formatearMoneda(valor);
        return 'S/ ' + parseFloat(valor).toFixed(2);
    }

    // Promesa con los resultados; null si una búsqueda más nueva la reemplazó
    function obtenerResultados(termino) {
        var clave = termino.toLowerCase();
        if (cache[clave]) return Promise.resolve(cache[clave]);

        if (peticionEnCurso) peticionEnCurso.abort();
        var controlador = new AbortController();
        peticionEnCurso = controlador;

        var separador = opciones.url.indexOf('?') === -1 ? '?' : '&';
        return fetch(opciones.url + separador + 'q=' + encodeURIComponent(termino), { signal: controlador.signal })
            .then(function (respuesta) {
                if (!respuesta.ok) throw new Error('Respuesta ' + respuesta.status);
                return respuesta.json();
            })
            .then(function (datos) {
                if (peticionEnCurso === controlador) peticionEnCurso = null;
                if (!datos || !Array.isArray(datos.resultados)) throw new Error('Respuesta inesperada');
                cache[clave] = datos.resultados;
                return datos.resultados;
            })
            .catch(function (error) {
                if (error.name === 'AbortError') return null;
                throw error;
            });
    }

    function buscar(termino) {
        obtenerResultados(termino).then(function (resultados) {
            // Solo se dibuja si sigue siendo lo que la persona tiene escrito
            if (resultados === null || campo.value.trim() !== termino) return;
            mostrar(termino, resultados);
        }).catch(function () {
            contenedor.innerHTML = '<div class="pos-resultados__vacio">No se pudo buscar. Revisa tu conexión.</div>';
            contenedor.style.display = 'block';
        });
    }

    function mostrar(termino, resultados) {
        resultadosActuales = resultados;
        terminoActual = termino;
        indiceSeleccionado = -1;
        contenedor.innerHTML = '';

        if (!resultados.length) {
            var texto = opciones.textoSinResultados || 'No hay productos que coincidan con';
            contenedor.innerHTML = '<div class="pos-resultados__vacio">' + escaparHtml(texto) +
                ' "' + escaparHtml(termino) + '".</div>';
            contenedor.style.display = 'block';
            return;
        }

        resultados.forEach(function (producto, indice) {
            var item = document.createElement('div');
            item.className = 'pos-resultados__item';
            item.setAttribute('role', 'option');

            var imagen = producto.imagen
                ? '<img src="' + escaparHtml(producto.imagen) + '" alt="" class="pos-resultados__imagen" loading="lazy">'
                : '<div class="pos-resultados__imagen pos-resultados__imagen--vacia"><i class="fi fi-rs-picture"></i></div>';

            var detalle = [resaltarCoincidencias(producto.codigo, termino)];
            if (producto.categoria) detalle.push(escaparHtml(producto.categoria));
            detalle.push('Stock: ' + escaparHtml(producto.stock_actual));

            item.innerHTML =
                imagen +
                '<div class="pos-resultados__texto">' +
                    '<div class="pos-resultados__nombre">' + resaltarCoincidencias(producto.nombre, termino) + '</div>' +
                    '<div class="pos-resultados__meta">' + detalle.join(' · ') + '</div>' +
                '</div>' +
                (opciones.mostrarPrecio && producto.precio_venta != null
                    ? '<div class="pos-resultados__precio">' + formatearPrecio(producto.precio_venta) + '</div>'
                    : '');

            // mousedown en vez de click: se elige antes de que el campo pierda el foco
            item.addEventListener('mousedown', function (e) {
                e.preventDefault();
                elegir(producto);
            });
            item.addEventListener('mouseenter', function () { marcar(indice); });
            contenedor.appendChild(item);
        });

        contenedor.style.display = 'block';
    }

    function marcar(indice) {
        var items = contenedor.querySelectorAll('.pos-resultados__item');
        indiceSeleccionado = indice;
        items.forEach(function (item, i) {
            var activo = i === indice;
            item.classList.toggle('pos-resultados__item--activo', activo);
            item.setAttribute('aria-selected', activo ? 'true' : 'false');
            if (activo) item.scrollIntoView({ block: 'nearest' });
        });
    }

    function mover(paso) {
        if (!resultadosActuales.length) return;
        contenedor.style.display = 'block';
        var nuevo = indiceSeleccionado + paso;
        if (nuevo < 0) nuevo = resultadosActuales.length - 1;
        if (nuevo >= resultadosActuales.length) nuevo = 0;
        marcar(nuevo);
    }

    function cerrar() {
        contenedor.style.display = 'none';
        indiceSeleccionado = -1;
    }

    function elegir(producto) {
        cerrar();
        opciones.alElegir(producto);
    }

    // --- Eventos del campo ---
    campo.addEventListener('click', function () { buscar(campo.value.trim()); });

    campo.addEventListener('input', function () {
        var termino = campo.value.trim();
        clearTimeout(temporizador);
        var guardado = cache[termino.toLowerCase()];
        if (guardado) {
            mostrar(termino, guardado);
            return;
        }
        temporizador = setTimeout(function () { buscar(termino); }, 120);
    });

    campo.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            mover(e.key === 'ArrowDown' ? 1 : -1);
            return;
        }
        if (e.key === 'Escape') {
            cerrar();
            return;
        }
        if (e.key !== 'Enter') return;

        e.preventDefault();
        var termino = campo.value.trim();
        if (!termino) return;
        clearTimeout(temporizador);

        // Resultado marcado con las flechas
        if (indiceSeleccionado >= 0 && resultadosActuales[indiceSeleccionado] && terminoActual === termino) {
            elegir(resultadosActuales[indiceSeleccionado]);
            return;
        }

        obtenerResultados(termino).then(function (resultados) {
            if (resultados === null) return;
            var exacto = resultados.find(function (p) { return p.codigo.toLowerCase() === termino.toLowerCase(); });
            if (opciones.enterDirecto && (exacto || resultados.length === 1)) {
                elegir(exacto || resultados[0]);
                if (typeof flashScanner === 'function') flashScanner('rgba(76, 175, 80, 0.6)');
            } else {
                mostrar(termino, resultados);
                if (resultados.length) mover(1);
                if (opciones.enterDirecto && typeof flashScanner === 'function') flashScanner('rgba(244, 67, 54, 0.6)');
            }
        });
    });

    campo.addEventListener('blur', function () { setTimeout(cerrar, 150); });

    return { buscar: buscar, cerrar: cerrar };
}
