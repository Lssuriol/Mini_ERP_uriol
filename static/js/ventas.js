/*
 * Lógica del Punto de Venta (POS).
 *
 * Mantiene el carrito en memoria (arreglo `carritoVenta`) y lo envía como
 * JSON al backend, donde `procesar_venta` se encarga de crear la venta,
 * el detalle y descontar el stock dentro de una transacción atómica.
 */

var carritoVenta = [];

document.addEventListener('DOMContentLoaded', function () {
    var campoBusqueda = document.getElementById('pos-campo-busqueda');
    var contenedorResultados = document.getElementById('pos-resultados');
    var botonRegistrarVenta = document.getElementById('pos-boton-registrar-venta');

    if (!campoBusqueda) return; // No estamos en la página del POS.

    // Buscador compartido (static/js/buscador_productos.js)
    crearBuscadorProductos({
        campo: campoBusqueda,
        contenedor: contenedorResultados,
        url: '/caja/api/productos/',
        mostrarPrecio: true,
        enterDirecto: true,
        textoSinResultados: 'No hay productos con stock que coincidan con',
        alElegir: function (producto) {
            agregarProductoAlCarrito(producto);
            campoBusqueda.value = '';
            campoBusqueda.focus();
        },
    });

    botonRegistrarVenta.addEventListener('click', registrarVenta);

    renderizarCarrito();

    if (typeof initScanner === 'function') {
        initScanner('pos-lector-camara', function(decodedText) {
            campoBusqueda.value = decodedText;
            var event = new KeyboardEvent('keydown', {
                key: 'Enter',
                code: 'Enter',
                which: 13,
                keyCode: 13,
                bubbles: true
            });
            campoBusqueda.dispatchEvent(event);
        });
    }

    var botonBuscarRuc = document.getElementById('pos-btn-buscar-ruc');
    if (botonBuscarRuc) {
        botonBuscarRuc.addEventListener('click', function() {
            var documento = document.getElementById('id_cliente_documento').value.trim();
            var mensajeEstado = document.getElementById('pos-mensaje-estado');
            var inputNombre = document.getElementById('id_cliente_nombre');
            
            if (documento.length !== 8 && documento.length !== 11) {
                mensajeEstado.textContent = 'Escribe un DNI (8 dígitos) o RUC (11 dígitos).';
                mensajeEstado.className = 'alerta alerta--error';
                return;
            }
            
            var tipoConsulta = documento.length === 8 ? 'DNI' : 'RUC';
            
            botonBuscarRuc.disabled = true;
            botonBuscarRuc.innerHTML = '...';
            mensajeEstado.textContent = 'Buscando...';
            mensajeEstado.className = 'alerta alerta--info';
            
            fetch('/caja/api/consultar-documento/?numero=' + encodeURIComponent(documento))
                .then(leerRespuesta)
                .then(function(resultado) {
                    var datos = resultado.datos;
                    botonBuscarRuc.disabled = false;
                    botonBuscarRuc.innerHTML = '<i class="fi fi-rs-search"></i>';
                    if (datos.exito) {
                        inputNombre.value = datos.nombre;
                        mensajeEstado.textContent = 'Cliente encontrado.';
                        mensajeEstado.className = 'alerta alerta--exito';
                    } else {
                        mensajeEstado.textContent = datos.mensaje;
                        mensajeEstado.className = 'alerta alerta--error';
                    }
                })
                .catch(function() {
                    botonBuscarRuc.disabled = false;
                    botonBuscarRuc.innerHTML = '<i class="fi fi-rs-search"></i>';
                    mensajeEstado.textContent = 'No se pudo buscar el documento.';
                    mensajeEstado.className = 'alerta alerta--error';
                });
        });
    }
});

// Lee la respuesta del servidor aunque no sea JSON (sesión cerrada, error del sistema, etc.)
function leerRespuesta(respuesta) {
    if (respuesta.redirected && respuesta.url.indexOf('/usuarios/ingresar') !== -1) {
        return Promise.resolve({ ok: false, datos: { exito: false, mensaje: 'Tu sesión se cerró. Recarga la página e ingresa de nuevo.' } });
    }
    return respuesta.json()
        .catch(function () {
            var mensaje = respuesta.status >= 500
                ? 'Ocurrió un error en el sistema. Inténtalo de nuevo en unos minutos.'
                : 'No se pudo completar la operación. Recarga la página e inténtalo de nuevo.';
            return { exito: false, mensaje: mensaje };
        })
        .then(function (datos) { return { ok: respuesta.ok, datos: datos }; });
}

function agregarProductoAlCarrito(producto) {
    var lineaExistente = carritoVenta.find(function (linea) { return linea.producto_id === producto.id; });

    if (lineaExistente) {
        if (lineaExistente.cantidad < producto.stock_actual) {
            lineaExistente.cantidad += 1;
        }
    } else {
        carritoVenta.push({
            producto_id: producto.id,
            nombre: producto.nombre,
            precio_venta: parseFloat(producto.precio_venta),
            stock_actual: producto.stock_actual,
            afectacion_igv: producto.afectacion_igv || 'GRAVADO',
            cantidad: 1,
            imagen: producto.imagen,
        });
    }

    renderizarCarrito();
}

function actualizarCantidad(productoId, nuevaCantidad) {
    var linea = carritoVenta.find(function (l) { return l.producto_id === productoId; });
    if (!linea) return;

    nuevaCantidad = parseInt(nuevaCantidad, 10);
    if (isNaN(nuevaCantidad) || nuevaCantidad < 1) nuevaCantidad = 1;
    if (nuevaCantidad > linea.stock_actual) nuevaCantidad = linea.stock_actual;

    linea.cantidad = nuevaCantidad;
    renderizarCarrito();
}

function quitarDelCarrito(productoId) {
    carritoVenta = carritoVenta.filter(function (linea) { return linea.producto_id !== productoId; });
    renderizarCarrito();
}

function renderizarCarrito() {
    var cuerpoTabla = document.getElementById('pos-carrito-cuerpo');
    var totalVenta = 0;

    if (carritoVenta.length === 0) {
        cuerpoTabla.innerHTML = '<tr><td colspan="5" class="pos-carrito-vacio">Busca un producto arriba o escanéalo para agregarlo.</td></tr>';
    } else {
        cuerpoTabla.innerHTML = '';
        carritoVenta.forEach(function (linea) {
            var subtotalLinea = linea.precio_venta * linea.cantidad;
            totalVenta += subtotalLinea;

            var fila = document.createElement('tr');
            fila.className = 'pos-carrito__fila';
            
            var imgHtml = linea.imagen 
                ? '<img src="' + linea.imagen + '" style="width: 32px; height: 32px; object-fit: cover; border-radius: 4px; flex-shrink: 0;">'
                : '<div style="width: 32px; height: 32px; background: #f1f5f9; border-radius: 4px; flex-shrink: 0;"></div>';

            fila.innerHTML =
                '<td><div class="pos-carrito__producto">' + imgHtml + '<span>' + escaparHtml(linea.nombre) + '</span></div></td>' +
                '<td class="celda-numerica">' + formatearMoneda(linea.precio_venta) + '</td>' +
                '<td><div class="pos-cantidad">' +
                '<button type="button" class="pos-cantidad__boton" data-restar-id="' + linea.producto_id + '" aria-label="Quitar uno">−</button>' +
                '<input type="number" inputmode="numeric" min="1" max="' + linea.stock_actual + '" value="' + linea.cantidad +
                '" class="pos-carrito__cantidad" data-producto-id="' + linea.producto_id + '" aria-label="Cantidad">' +
                '<button type="button" class="pos-cantidad__boton" data-sumar-id="' + linea.producto_id + '" aria-label="Agregar uno"' +
                (linea.cantidad >= linea.stock_actual ? ' disabled' : '') + '>+</button>' +
                '</div></td>' +
                '<td class="celda-numerica">' + formatearMoneda(subtotalLinea) + '</td>' +
                '<td class="celda-acciones"><button type="button" class="boton boton--secundario boton--pequeno" ' +
                'data-quitar-id="' + linea.producto_id + '" aria-label="Quitar ' + escaparHtml(linea.nombre) + '">Quitar</button></td>';
            cuerpoTabla.appendChild(fila);
        });

        cuerpoTabla.querySelectorAll('.pos-carrito__cantidad').forEach(function (input) {
            input.addEventListener('change', function () {
                actualizarCantidad(parseInt(input.dataset.productoId, 10), input.value);
            });
        });

        cuerpoTabla.querySelectorAll('[data-restar-id]').forEach(function (boton) {
            boton.addEventListener('click', function () {
                var id = parseInt(boton.dataset.restarId, 10);
                var linea = carritoVenta.find(function (l) { return l.producto_id === id; });
                if (linea && linea.cantidad <= 1) quitarDelCarrito(id);
                else if (linea) actualizarCantidad(id, linea.cantidad - 1);
            });
        });
        cuerpoTabla.querySelectorAll('[data-sumar-id]').forEach(function (boton) {
            boton.addEventListener('click', function () {
                var id = parseInt(boton.dataset.sumarId, 10);
                var linea = carritoVenta.find(function (l) { return l.producto_id === id; });
                if (linea) actualizarCantidad(id, linea.cantidad + 1);
            });
        });

        cuerpoTabla.querySelectorAll('[data-quitar-id]').forEach(function (boton) {
            boton.addEventListener('click', function () {
                quitarDelCarrito(parseInt(boton.dataset.quitarId, 10));
            });
        });
    }

    // Solo los productos gravados llevan IGV; los exonerados e inafectos no.
    var tasaIgv = parseFloat(document.getElementById('pos-tasa-igv').value);
    var totalGravado = carritoVenta.reduce(function (suma, l) {
        return l.afectacion_igv === 'GRAVADO' ? suma + l.precio_venta * l.cantidad : suma;
    }, 0);
    var igv = totalGravado - totalGravado / (1 + tasaIgv);
    var valorVenta = totalVenta - igv;

    document.getElementById('pos-resumen-subtotal').textContent = formatearMoneda(valorVenta);
    document.getElementById('pos-resumen-igv').textContent = formatearMoneda(igv);
    document.getElementById('pos-resumen-total').textContent = formatearMoneda(totalVenta);

    // Barra inferior en celulares: cuántos productos y total a cobrar
    var barra = document.getElementById('pos-barra-movil');
    if (barra) {
        var unidades = carritoVenta.reduce(function (suma, l) { return suma + l.cantidad; }, 0);
        barra.hidden = carritoVenta.length === 0;
        document.getElementById('pos-barra-cantidad').textContent = unidades + (unidades === 1 ? ' producto' : ' productos');
        document.getElementById('pos-barra-total').textContent = formatearMoneda(totalVenta);
    }

    document.getElementById('pos-boton-registrar-venta').disabled = carritoVenta.length === 0;
}

function registrarVenta() {
    var mensajeEstado = document.getElementById('pos-mensaje-estado');
    mensajeEstado.textContent = '';
    mensajeEstado.className = '';

    var tipoComprobante = document.getElementById('id_tipo_comprobante').value;
    var clienteNombre = document.getElementById('id_cliente_nombre').value.trim();
    var clienteDocumento = document.getElementById('id_cliente_documento').value.trim();
    var clienteEmail = '';
    var inputEmail = document.getElementById('id_cliente_email');
    if (inputEmail) {
        clienteEmail = inputEmail.value.trim();
    }

    if (tipoComprobante === 'FACTURA') {
        if (clienteDocumento.length !== 11 || !clienteNombre || clienteNombre.toLowerCase() === 'cliente varios') {
            mensajeEstado.textContent = 'La factura necesita RUC y razón social.';
            mensajeEstado.className = 'alerta alerta--error';
            var datosCliente = document.getElementById('pos-datos-cliente');
            if (datosCliente) datosCliente.open = true;
            document.getElementById('id_cliente_documento').focus();
            return;
        }
    }

    // SUNAT: boleta de más de S/ 700 → DNI y nombre del cliente
    var totalCarrito = carritoVenta.reduce(function (suma, l) { return suma + l.precio_venta * l.cantidad; }, 0);
    if (tipoComprobante === 'BOLETA' && Math.round(totalCarrito * 100) > 70000) {
        var documentoValido = /^(\d{8}|\d{11})$/.test(clienteDocumento);
        if (!documentoValido || !clienteNombre || clienteNombre.toLowerCase() === 'cliente varios') {
            mensajeEstado.textContent = 'Boletas de más de S/ 700 necesitan el DNI y el nombre del cliente.';
            mensajeEstado.className = 'alerta alerta--error';
            var datosClienteBoleta = document.getElementById('pos-datos-cliente');
            if (datosClienteBoleta) datosClienteBoleta.open = true;
            document.getElementById(documentoValido ? 'id_cliente_nombre' : 'id_cliente_documento').focus();
            return;
        }
    }

    var metodoPago = document.getElementById('id_metodo_pago').value;

    if (metodoPago === 'TARJETA' && document.getElementById('pos-modal-tarjeta')) {
        var totalTexto = document.getElementById('pos-resumen-total').textContent;
        document.getElementById('pos-monto-cobrar').textContent = totalTexto;
        document.getElementById('pos-modal-tarjeta').style.display = 'flex';
        return;
    }

    procesarEnvioVenta();
}

function procesarEnvioVenta(datosPOS) {
    datosPOS = datosPOS || {};
    var mensajeEstado = document.getElementById('pos-mensaje-estado');
    var boton = document.getElementById('pos-boton-registrar-venta');
    boton.disabled = true;
    boton.textContent = 'Procesando comprobante...';

    var cuerpoPeticion = {
        carrito: carritoVenta.map(function (linea) {
            return { producto_id: linea.producto_id, cantidad: linea.cantidad };
        }),
        tipo_comprobante: document.getElementById('id_tipo_comprobante').value,
        metodo_pago: document.getElementById('id_metodo_pago').value,
        cliente_nombre: document.getElementById('id_cliente_nombre').value.trim(),
        cliente_documento: document.getElementById('id_cliente_documento').value.trim(),
        cliente_email: document.getElementById('id_cliente_email') ? document.getElementById('id_cliente_email').value.trim() : '',
        comentario: document.getElementById('id_comentario') ? document.getElementById('id_comentario').value.trim() : '',
        pos_operador: datosPOS.pos_operador || '',
        pos_tipo_tarjeta: datosPOS.pos_tipo_tarjeta || '',
        pos_numero_autorizacion: datosPOS.pos_numero_autorizacion || '',
        pos_ultimos_digitos: datosPOS.pos_ultimos_digitos || '',
    };

    fetch('/caja/api/registrar-venta/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': obtenerCookie('csrftoken'),
        },
        body: JSON.stringify(cuerpoPeticion),
    })
        .then(leerRespuesta)
        .then(function (resultado) {
            if (resultado.ok && resultado.datos.exito) {
                if (resultado.datos.estado_fe === 'ACEPTADA') {
                    mensajeEstado.textContent = 'Venta registrada.';
                    mensajeEstado.className = 'alerta alerta--exito';
                } else if (resultado.datos.estado_fe === 'PENDIENTE' || resultado.datos.estado_fe === 'ERROR' || resultado.datos.estado_fe === 'RECHAZADA') {
                    mensajeEstado.textContent = 'Venta registrada. Comprobante pendiente de envío a SUNAT.';
                    mensajeEstado.className = 'alerta alerta--info';
                } else {
                    mensajeEstado.textContent = 'Venta registrada.';
                    mensajeEstado.className = 'alerta alerta--exito';
                }
                
                setTimeout(function() {
                    var imprimir = document.getElementById('pos-imprimir-auto');
                    var conImpresion = imprimir && imprimir.value === '1';
                    window.location.href = resultado.datos.url_comprobante + (conImpresion ? '?imprimir=auto' : '');
                }, 1500);
            } else {
                mensajeEstado.textContent = resultado.datos.mensaje || 'No se pudo registrar la venta.';
                mensajeEstado.className = 'alerta alerta--error';
                boton.disabled = false;
                boton.textContent = 'Cobrar y registrar venta';
            }
        })
        .catch(function (error) {
            console.error('Error:', error);
            mensajeEstado.textContent = 'Sin conexión. Inténtalo de nuevo.';
            mensajeEstado.className = 'alerta alerta--error';
            boton.disabled = false;
            boton.textContent = 'Cobrar y registrar venta';
        });
}

// Configurar modal POS
document.addEventListener('DOMContentLoaded', function() {
    var btnCancelarPOS = document.getElementById('pos-btn-cancelar-tarjeta');
    var btnConfirmarPOS = document.getElementById('pos-btn-confirmar-tarjeta');
    var modalPOS = document.getElementById('pos-modal-tarjeta');

    if (btnCancelarPOS) {
        btnCancelarPOS.addEventListener('click', function() {
            modalPOS.style.display = 'none';
        });
    }

    if (btnConfirmarPOS) {
        btnConfirmarPOS.addEventListener('click', function() {
            var btnOriginal = document.getElementById('pos-boton-registrar-venta');
            // Cambiar el texto del botón del modal para dar feedback
            btnConfirmarPOS.disabled = true;
            btnConfirmarPOS.textContent = 'Enviando...';

            var datosPOS = {
                pos_operador: document.getElementById('pos-input-operador').value,
                pos_tipo_tarjeta: document.getElementById('pos-input-tipo-tarjeta').value,
                pos_numero_autorizacion: document.getElementById('pos-input-autorizacion').value.trim(),
                pos_ultimos_digitos: document.getElementById('pos-input-ultimos-digitos').value.trim(),
            };

            modalPOS.style.display = 'none';
            procesarEnvioVenta(datosPOS);
            
            // Restaurar modal
            setTimeout(function() {
                btnConfirmarPOS.disabled = false;
                btnConfirmarPOS.textContent = 'Confirmar pago';
            }, 1000);
        });
    }
});


// Botones para elegir comprobante y forma de pago (actualizan el <select> oculto)
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.selector-opciones').forEach(function (grupo) {
        var select = document.getElementById(grupo.dataset.select);
        if (!select) return;
        var botones = grupo.querySelectorAll('.selector-opciones__opcion');

        function marcar(valor) {
            select.value = valor;
            botones.forEach(function (b) {
                var activo = b.dataset.valor === valor;
                b.classList.toggle('selector-opciones__opcion--activa', activo);
                b.setAttribute('aria-pressed', activo ? 'true' : 'false');
            });
            select.dispatchEvent(new Event('change'));
        }
        botones.forEach(function (b) {
            b.addEventListener('click', function () { marcar(b.dataset.valor); });
        });
        marcar(select.value);
    });

    // Con factura los datos del cliente son obligatorios: se abren y se avisa
    var selectComprobante = document.getElementById('id_tipo_comprobante');
    var datosCliente = document.getElementById('pos-datos-cliente');
    var aviso = document.getElementById('pos-cliente-aviso');
    function revisarFactura() {
        if (!selectComprobante || !datosCliente) return;
        var esFactura = selectComprobante.value === 'FACTURA';
        if (esFactura) datosCliente.open = true;
        if (aviso) aviso.textContent = esFactura ? '(obligatorio para factura)' : '(opcional)';
    }
    if (selectComprobante) selectComprobante.addEventListener('change', revisarFactura);
    revisarFactura();
});

// El ejemplo del comentario cambia según la forma de pago elegida
document.addEventListener('DOMContentLoaded', function () {
    var selectPago = document.getElementById('id_metodo_pago');
    var comentario = document.getElementById('id_comentario');
    if (!selectPago || !comentario) return;
    var ejemplos = {
        YAPE_PLIN: 'Ej.: N° de operación de Yape 123456, pagó Juan Pérez',
        TRANSFERENCIA: 'Ej.: Transferencia BCP, n° de operación 123456',
        TARJETA: 'Ej.: Cliente pidió factura después',
        EFECTIVO: 'Ej.: Recoge mañana en tienda'
    };
    function actualizarEjemplo() {
        comentario.placeholder = ejemplos[selectPago.value] || 'Ej.: Recoge mañana en tienda';
    }
    selectPago.addEventListener('change', actualizarEjemplo);
    actualizarEjemplo();
});

// Celulares: "Cobrar" baja suavemente al panel de cobro
document.addEventListener('DOMContentLoaded', function () {
    var cobrar = document.getElementById('pos-barra-cobrar');
    if (!cobrar) return;
    cobrar.addEventListener('click', function (e) {
        e.preventDefault();
        document.getElementById('pos-cobro').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
});
