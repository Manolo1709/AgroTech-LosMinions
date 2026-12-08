/* Tema de los paneles en iframe: se decide aquí mismo, antes de pintar, para no depender de que la app
   llegue a tiempo (si no, el panel se pintaba claro dentro de la app en oscuro). Sigue a la app si cambia. */
(function () {
  var h = document.documentElement, padre = null;
  try { if (window.parent !== window) padre = window.parent.document.documentElement; } catch (e) { padre = null; }
  var sistema = window.matchMedia && matchMedia("(prefers-color-scheme: dark)");
  function valido(t) { return t === "claro" || t === "oscuro"; }
  function aplica() {
    var t = padre && padre.getAttribute("data-tilth-tema");
    if (!valido(t)) { try { t = localStorage.getItem("tilth_tema"); } catch (e) { t = null; } }
    if (!valido(t)) t = sistema && sistema.matches ? "oscuro" : "claro";
    if (h.getAttribute("data-tilth-tema") !== t) h.setAttribute("data-tilth-tema", t);
  }
  aplica();
  if (padre && window.MutationObserver) new MutationObserver(aplica).observe(padre, { attributes: true, attributeFilter: ["data-tilth-tema"] });
  addEventListener("storage", function (e) { if (e.key === "tilth_tema" || e.key === null) aplica(); });
  if (sistema && sistema.addEventListener) sistema.addEventListener("change", aplica);
})();
