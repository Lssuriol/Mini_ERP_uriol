/*
 * Gráficos del ERP (Chart.js) con reglas comunes:
 * - Gráficos circulares con el % sobre cada parte, el total al centro y una
 *   leyenda que muestra monto y % de cada opción (se entiende sin pasar el mouse).
 * - Paleta de colores revisada para personas con daltonismo, en orden fijo.
 * - Más de 6 partes se agrupan en "Otros" para que el gráfico siga siendo legible.
 */

// Orden fijo: el primer dato siempre usa el primer color, el segundo el segundo...
var PALETA_CATEGORICA = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6'];
var COLOR_OTROS = '#9a9890';
// Sobre amarillo se lee mejor texto oscuro
var COLORES_CON_TEXTO_OSCURO = ['#eda100'];
var MAXIMO_PARTES = 6;

// Mismo formato que el resto del sistema: 1 234,56
function formatoNumero(valor, decimales) {
    var partes = Number(valor || 0).toFixed(decimales).split('.');
    partes[0] = partes[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return partes.join(',');
}

function formatoSoles(valor) {
    return 'S/ ' + formatoNumero(valor, 2);
}

function formatoPorcentaje(valor) {
    return formatoNumero(valor, 1).replace(/,0$/, '') + '%';
}

function escaparTexto(texto) {
    var div = document.createElement('div');
    div.textContent = texto;
    return div.innerHTML;
}

// Agrupa las partes pequeñas en "Otros" (los datos ya vienen de mayor a menor)
function agruparEnOtros(etiquetas, valores) {
    if (etiquetas.length <= MAXIMO_PARTES) return { etiquetas: etiquetas, valores: valores };
    var resto = valores.slice(MAXIMO_PARTES - 1).reduce(function (a, b) { return a + b; }, 0);
    return {
        etiquetas: etiquetas.slice(0, MAXIMO_PARTES - 1).concat(['Otros']),
        valores: valores.slice(0, MAXIMO_PARTES - 1).concat([resto]),
    };
}

// Escribe el % encima de cada parte del círculo (solo si la parte es suficientemente grande)
var pluginPorcentajes = {
    id: 'porcentajesEnPartes',
    afterDatasetsDraw: function (grafico) {
        var datos = grafico.data.datasets[0];
        var total = datos.data.reduce(function (a, b) { return a + b; }, 0);
        if (!total) return;
        var ctx = grafico.ctx;
        ctx.save();
        ctx.font = '600 12px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        grafico.getDatasetMeta(0).data.forEach(function (arco, i) {
            var porcentaje = datos.data[i] / total * 100;
            if (porcentaje < 5) return; // muy pequeño: se lee en la leyenda
            var punto = arco.tooltipPosition();
            var color = datos.backgroundColor[i];
            ctx.fillStyle = COLORES_CON_TEXTO_OSCURO.indexOf(color) !== -1 ? '#0b0b0b' : '#ffffff';
            ctx.fillText(formatoPorcentaje(porcentaje), punto.x, punto.y);
        });
        ctx.restore();
    },
};

// Escribe el total en el centro del círculo
var pluginTotalCentro = {
    id: 'totalAlCentro',
    afterDraw: function (grafico) {
        var opciones = grafico.options.plugins.totalAlCentro;
        if (!opciones) return;
        var arco = grafico.getDatasetMeta(0).data[0];
        if (!arco) return;
        var ctx = grafico.ctx;
        ctx.save();
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = '#101828';
        ctx.font = '700 16px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
        ctx.fillText(opciones.texto, arco.x, arco.y - 8);
        ctx.fillStyle = '#475467';
        ctx.font = '12px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
        ctx.fillText(opciones.subtitulo, arco.x, arco.y + 12);
        ctx.restore();
    },
};

/*
 * Gráfico circular con % en cada parte, total al centro y leyenda con valores.
 *   idCanvas:  <canvas> donde se dibuja
 *   idLeyenda: contenedor donde se escribe la leyenda (lista de valores)
 *   etiquetas / valores: datos ordenados de mayor a menor
 */
function crearGraficoCircular(idCanvas, idLeyenda, etiquetas, valores, opciones) {
    opciones = opciones || {};
    var lienzo = document.getElementById(idCanvas);
    var leyenda = document.getElementById(idLeyenda);
    if (!lienzo) return;

    var total = valores.reduce(function (a, b) { return a + b; }, 0);
    if (!total) {
        lienzo.parentNode.innerHTML = '<p class="grafico-vacio">Aún no hay ventas en este periodo.</p>';
        if (leyenda) leyenda.innerHTML = '';
        return;
    }

    var datos = agruparEnOtros(etiquetas, valores);
    var colores = datos.etiquetas.map(function (etiqueta, i) {
        return etiqueta === 'Otros' ? COLOR_OTROS : PALETA_CATEGORICA[i % PALETA_CATEGORICA.length];
    });

    new Chart(lienzo, {
        type: 'doughnut',
        data: {
            labels: datos.etiquetas,
            datasets: [{
                data: datos.valores,
                backgroundColor: colores,
                borderColor: '#ffffff',
                borderWidth: 2,
                hoverOffset: 6,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '58%',
            plugins: {
                legend: { display: false }, // usamos la leyenda propia con valores
                totalAlCentro: { texto: formatoSoles(total), subtitulo: opciones.subtitulo || 'en total' },
                tooltip: {
                    callbacks: {
                        label: function (ctx) {
                            return ' ' + ctx.label + ': ' + formatoSoles(ctx.parsed) + ' (' +
                                formatoPorcentaje(ctx.parsed / total * 100) + ')';
                        },
                    },
                },
            },
        },
        plugins: [pluginPorcentajes, pluginTotalCentro],
    });

    if (leyenda) {
        leyenda.innerHTML = datos.etiquetas.map(function (etiqueta, i) {
            return '<li class="leyenda-valores__fila">' +
                '<span class="leyenda-valores__color" style="background:' + colores[i] + '"></span>' +
                '<span class="leyenda-valores__nombre">' + escaparTexto(etiqueta) + '</span>' +
                '<span class="leyenda-valores__monto">' + formatoSoles(datos.valores[i]) + '</span>' +
                '<span class="leyenda-valores__porcentaje">' + formatoPorcentaje(datos.valores[i] / total * 100) + '</span>' +
                '</li>';
        }).join('');
    }
}

// Opciones comunes para barras y líneas: ejes discretos y montos en soles
function opcionesEjeSoles(extra) {
    var base = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: false } },
        scales: {
            y: {
                beginAtZero: true,
                grid: { color: '#e4e7ec' },
                border: { display: false },
                ticks: { color: '#475467', callback: function (v) { return 'S/ ' + formatoNumero(v, 0); } },
            },
            x: {
                grid: { display: false },
                ticks: { color: '#475467', maxRotation: 0, autoSkip: true },
            },
        },
    };
    return Object.assign(base, extra || {});
}
