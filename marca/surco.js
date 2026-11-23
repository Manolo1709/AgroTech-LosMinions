/* Tilth · gráfica "Surco" para la tarjeta de sensor.
   Dibuja las últimas lecturas como una línea que atraviesa la franja rayada del tempero.
   Al pasar el ratón, la cifra grande de la tarjeta muestra el valor de esa hora.

   Uso:
     tilthSurco(document.querySelector('#mi-tarjeta'), {
       datos:  [33,34,34,36,35,37,38,38,37,39,40,40,41],  // lecturas, de la más antigua a la actual
       rango:  [30, 60],                                    // tempero (rango óptimo)
       escala: [10, 70]                                     // mínimo y máximo del eje vertical
     });
*/
(function (global) {
  var NS = 'http://www.w3.org/2000/svg';
  var COLOR = { ok: '#367024', vigilar: '#8a5d0c', alerta: '#a63f18', tinta: '#13140e', cal: '#f4f3e8', tempero: '#367024' };
  var n = 0;

  function el(name, attrs) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  function tilthSurco(card, o) {
    var svg = card.querySelector('.tilth-surco__grafica');
    var valor = card.querySelector('.tilth-surco__valor');
    var estado = card.getAttribute('data-estado') || 'ok';
    var d = o.datos, lo = o.escala[0], hi = o.escala[1], id = 'tilth-tempero-' + (++n);
    var fmt = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 });
    var hover = global.matchMedia && global.matchMedia('(hover: hover)').matches;
    var reduce = global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var pts = [], punto, guia, primera = true;

    // El viewBox mide lo mismo que la gráfica en pantalla: así el punto es redondo y el trazo no se deforma.
    function dibujar() {
      var W = Math.round(svg.getBoundingClientRect().width) || 200, H = Math.round(svg.getBoundingClientRect().height) || 76, M = 5;
      function y(v) { return M + (H - 2 * M) * (1 - (v - lo) / (hi - lo)); }
      svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
      svg.setAttribute('aria-hidden', 'true');
      svg.innerHTML = '';

      var defs = el('defs', {}), pat = el('pattern', { id: id, width: 7, height: 7, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(-45)' });
      pat.appendChild(el('rect', { width: 3, height: 7, fill: COLOR.tempero, opacity: .3 }));
      defs.appendChild(pat); svg.appendChild(defs);

      var top = y(o.rango[1]), bot = y(o.rango[0]);
      svg.appendChild(el('rect', { x: 0, y: top, width: W, height: bot - top, fill: 'url(#' + id + ')' }));
      [top, bot].forEach(function (yy) {
        svg.appendChild(el('line', { x1: 0, x2: W, y1: yy, y2: yy, stroke: COLOR.tempero, 'stroke-opacity': .6, 'stroke-dasharray': '2 3' }));
      });

      pts = d.map(function (v, i) { return [M + i / (d.length - 1) * (W - 2 * M), y(v)]; });
      var linea = el('polyline', {
        points: pts.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join(' '),
        fill: 'none', stroke: COLOR.tinta, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round'
      });
      svg.appendChild(linea);
      guia = el('line', { y1: 0, y2: H, stroke: COLOR.tinta, 'stroke-opacity': 0 });
      svg.appendChild(guia);
      punto = el('circle', { r: 4, fill: COLOR[estado] || COLOR.ok, stroke: COLOR.cal, 'stroke-width': 2 });
      svg.appendChild(punto);
      en(d.length - 1);

      // La línea se revela una vez, de izquierda a derecha (900 ms, ease-out).
      if (primera && !reduce && linea.animate) {
        linea.animate([{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }], { duration: 900, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' });
      }
      primera = false;
    }

    function en(i) {
      var p = pts[i];
      punto.setAttribute('cx', p[0]); punto.setAttribute('cy', p[1]);
      guia.setAttribute('x1', p[0]); guia.setAttribute('x2', p[0]);
      if (valor && valor.firstChild) valor.firstChild.nodeValue = fmt.format(d[i]);
    }

    dibujar();
    if (global.ResizeObserver) new ResizeObserver(function () { dibujar(); }).observe(svg);

    // Recorrer la gráfica con el ratón (solo en dispositivos con hover)
    if (hover) {
      svg.style.cursor = 'crosshair';
      svg.addEventListener('pointermove', function (e) {
        var r = svg.getBoundingClientRect();
        var i = Math.max(0, Math.min(d.length - 1, Math.round((e.clientX - r.left) / r.width * (d.length - 1))));
        guia.setAttribute('stroke-opacity', '.4'); en(i);
      });
      svg.addEventListener('pointerleave', function () { guia.setAttribute('stroke-opacity', '0'); en(d.length - 1); });
    }
  }

  global.tilthSurco = tilthSurco;
})(window);
