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
  document.addEventListener("click", function (e) {
    var boton = e.target.closest && e.target.closest("[data-tema-toggle]");
    if (!boton) return;
    preferencia = raiz.getAttribute("data-tilth-tema") === "oscuro" ? "claro" : "oscuro";
    try { localStorage.setItem(clave, preferencia); } catch (error) { /* conserva la elección en la página */ }
    aplicar();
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
