/* Tema de la aplicación y sus paneles del mismo origen. */
(function () {
  var clave = "tilth_tema", raiz = document.documentElement;
  var sistema = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)");
  var preferencia;

  try { preferencia = localStorage.getItem(clave); } catch (e) { /* almacenamiento no disponible */ }

  function sincronizarMarco(marco) {
    var doc;
    try { doc = marco.contentDocument; } catch (e) { return; }
    if (!doc || !doc.body || doc.URL === "about:blank") return;
    var tema = raiz.getAttribute("data-tilth-tema");
    if (doc.documentElement.getAttribute("data-tilth-tema") !== tema) {
      doc.documentElement.setAttribute("data-tilth-tema", tema);
    }
    if (!marco.hasAttribute("data-panel-adaptable")) return;

    function ajustar() {
      if (!marco.isConnected || marco.contentDocument !== doc) {
        if (observador) observador.disconnect();
        return;
      }
      var alto = Math.ceil(doc.body.getBoundingClientRect().height) + 2;
      if (alto > 2 && marco.style.height !== alto + "px") marco.style.height = alto + "px";
    }

    if (marco.tilthDocumento !== doc) {
      if (marco.tilthObservador) marco.tilthObservador.disconnect();
      var observador = window.ResizeObserver && new ResizeObserver(function () {
        requestAnimationFrame(ajustar);
      });
      if (observador) observador.observe(doc.body);
      marco.tilthDocumento = doc;
      marco.tilthObservador = observador;
    }
    ajustar();
  }

  function botones() {
    var oscuro = raiz.getAttribute("data-tilth-tema") === "oscuro";
    document.querySelectorAll("[data-tema-toggle]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(oscuro));
      b.title = oscuro ? "Activar modo claro" : "Activar modo oscuro";
    });
  }

  function aplicar() {
    var tema = preferencia === "claro" || preferencia === "oscuro"
      ? preferencia : sistema && sistema.matches ? "oscuro" : "claro";
    raiz.setAttribute("data-tilth-tema", tema);
    botones();
    document.querySelectorAll(".campo iframe").forEach(sincronizarMarco);
  }

  aplicar();
  document.addEventListener("load", function (e) {
    var marco = e.target;
    if (marco.tagName === "IFRAME" && marco.closest(".campo")) sincronizarMarco(marco);
  }, true);
  // Cambio de tema como un horizonte: al pasar a oscuro la noche baja desde arriba; al pasar a claro el día
  // sube desde abajo. Una línea (verde de noche, dorada de día) marca el borde. Usa View Transitions:
  // el navegador fotografía la pantalla, cambiamos el tema debajo y destapamos la versión nueva.
  var DURACION = 650, CURVA = "cubic-bezier(0.77, 0, 0.175, 1)", cambiando = false;
  function elegir(tema) {
    preferencia = tema;
    try { localStorage.setItem(clave, preferencia); } catch (error) { /* conserva la elección en la página */ }
    aplicar();
  }
  document.addEventListener("click", function (e) {
    var boton = e.target.closest && e.target.closest("[data-tema-toggle]");
    if (!boton || cambiando) return;
    var nuevo = raiz.getAttribute("data-tilth-tema") === "oscuro" ? "claro" : "oscuro";
    var quieto = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!document.startViewTransition || quieto) { elegir(nuevo); return; }
    var noche = nuevo === "oscuro", linea = document.createElement("div");
    linea.className = "tema-horizonte" + (noche ? " tema-horizonte-noche" : "");
    document.body.appendChild(linea);
    cambiando = true; raiz.classList.add("tema-cambiando");
    var vt = document.startViewTransition(function () {
      elegir(nuevo);
    });
    vt.ready.then(function () {
      var t0 = document.timeline.currentTime;
      var corte = raiz.animate({ clipPath: [noche ? "inset(0 0 100% 0)" : "inset(100% 0 0 0)", "inset(0 0 0 0)"] },
        { duration: DURACION, easing: CURVA, pseudoElement: "::view-transition-new(root)" });
      // La línea viaja con el borde, en la misma animación (mismo arranque y misma curva)
      var alto = innerHeight - 3, ini = noche ? 0 : alto, fin = noche ? alto : 0;
      var grupo = "::view-transition-group(tilth-horizonte)";
      var mueve = raiz.animate({ transform: ["translateY(" + ini + "px)", "translateY(" + fin + "px)"] },
        { duration: DURACION, easing: CURVA, pseudoElement: grupo, fill: "both" });
      var apaga = raiz.animate([{ opacity: 1 }, { opacity: 1, offset: 0.8 }, { opacity: 0 }], { duration: DURACION, pseudoElement: grupo, fill: "both" });
      [corte, mueve, apaga].forEach(function (a) { a.startTime = t0; });
    }).catch(function () {});
    vt.finished.finally(function () { linea.remove(); raiz.classList.remove("tema-cambiando"); cambiando = false; });
  });
  window.addEventListener("storage", function (e) {
    if (e.key === clave || e.key === null) { preferencia = e.newValue; aplicar(); }
  });
  if (sistema && sistema.addEventListener) sistema.addEventListener("change", aplicar);
  else if (sistema && sistema.addListener) sistema.addListener(aplicar);

  if (window.MutationObserver) {
    var visor = "[data-tema-toggle], .campo iframe";
    new MutationObserver(function (cambios) {
      for (var cambio of cambios) {
        for (var nodo of cambio.addedNodes) {
          if (nodo.nodeType === 1 && (nodo.matches(visor) || nodo.querySelector(visor))) {
            aplicar();
            return;
          }
        }
      }
    }).observe(raiz, { subtree: true, childList: true });
  }
})();
