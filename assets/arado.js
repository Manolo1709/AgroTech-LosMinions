/* Tilth · "pasada de arado": la transición de los saltos del menú de la landing, para cambiar de página en la app.
   Cinco surcos en diagonal (los del logo) tapan la pantalla, cambiamos de página debajo y siguen su camino destapándola.
   Uso: window.tilthArado("/app/parcela/3"). Los paneles en iframe lo llaman con window.top.tilthArado(url). */
(function () {
  if (window.tilthArado) return;
  var KEY = "tilth_arado", E = "cubic-bezier(0.77,0,0.175,1)", D = 260, P = 30;
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var capa = null, bandas = [], activo = false;

  function css() {
    if (document.getElementById("arado-css")) return;
    var s = document.createElement("style"); s.id = "arado-css";
    s.textContent = ".arado{position:fixed;inset:0;z-index:2147483000;pointer-events:none;overflow:hidden;visibility:hidden}" +
      ".arado.on{visibility:visible;pointer-events:auto}" +
      ".arado-g{position:absolute;left:50%;top:50%;width:calc((100vw + 100vh)*.71);height:calc((100vw + 100vh)*.71);transform:translate(-50%,-50%) rotate(-45deg);display:flex;flex-direction:column;contain:strict}" +
      ".arado-g i{flex:1 1 0;display:block;background:#6cc24a;transform:scaleX(0);opacity:0;margin:-1px 0;will-change:transform,opacity;backface-visibility:hidden}" +
      ".arado-g i.h{background:#1b2a1f}" +
      ".arado.tapado .arado-g i{transform:none;opacity:1}";
    (document.head || document.documentElement).appendChild(s);
  }
  function crea() {
    if (capa && capa.isConnected) return capa;
    css();
    capa = document.createElement("div"); capa.className = "arado"; capa.setAttribute("aria-hidden", "true");
    var g = document.createElement("div"); g.className = "arado-g";
    // Proporciones del logo a lo largo de la diagonal: surco de la esquina, tres surcos con huecos y la mitad sólida
    [36, 8, 12, 8, 12, 8, 12, 8, 96].forEach(function (w, i) { var b = document.createElement("i"); b.style.flexGrow = w; if (i % 2) b.className = "h"; g.appendChild(b); });
    capa.appendChild(g); (document.body || document.documentElement).appendChild(capa);
    bandas = [].slice.call(g.children);
    return capa;
  }
  function tapa() {
    crea().classList.add("on");
    var a = bandas.map(function (b, i) {
      return b.animate([{ transform: "scaleX(0)", transformOrigin: "0 50%", opacity: 0 }, { transform: "scaleX(.02)", transformOrigin: "0 50%", opacity: 1, offset: .02 }, { transform: "scaleX(1)", transformOrigin: "0 50%", opacity: 1 }],
        { duration: D, delay: i * P, easing: E, fill: "both" });
    });
    return a[a.length - 1].finished.then(function () { capa.classList.add("tapado"); a.forEach(function (x) { x.cancel(); }); });
  }
  function destapa() {
    crea().classList.add("on", "tapado");
    var a = bandas.map(function (b, i) {
      return b.animate([{ transform: "scaleX(1)", transformOrigin: "100% 50%", opacity: 1 }, { transform: "scaleX(.02)", transformOrigin: "100% 50%", opacity: 1, offset: .98 }, { transform: "scaleX(0)", transformOrigin: "100% 50%", opacity: 0 }],
        { duration: D, delay: i * P, easing: E, fill: "forwards" });
    });
    capa.classList.remove("tapado");
    return a[a.length - 1].finished.then(function () { a.forEach(function (x) { x.cancel(); }); capa.classList.remove("on"); activo = false; });
  }
  // Espera a que la página nueva deje de cambiar (sin mutaciones durante 160 ms, como mucho 1,6 s)
  function quieta() {
    return new Promise(function (ok) {
      var t, fin = setTimeout(listo, 1600), mo = new MutationObserver(function () { clearTimeout(t); t = setTimeout(listo, 160); });
      function listo() { clearTimeout(t); clearTimeout(fin); mo.disconnect(); requestAnimationFrame(function () { requestAnimationFrame(ok); }); }
      mo.observe(document.body, { subtree: true, childList: true, characterData: true });
      t = setTimeout(listo, 160);
    });
  }
  // Navegación de la propia app (React Router) sin recargar; si no está, recarga normal
  function navega(url) {
    var u = new URL(url, location.href);
    if (window.__reflex && u.origin === location.origin) {
      var st = history.state || {}, idx = (typeof st.idx === "number" ? st.idx : 0) + 1;
      history.pushState({ usr: null, key: Math.random().toString(36).slice(2, 10), idx: idx }, "", u.pathname + u.search + u.hash);
      dispatchEvent(new PopStateEvent("popstate", { state: history.state }));
      return true;
    }
    try { sessionStorage.setItem(KEY, "1"); } catch (e) {}
    location.href = u.href;
    return false;
  }

  window.tilthArado = function (url) {
    if (activo) return;
    if (reduce || !Element.prototype.animate) { location.href = url; return; }
    activo = true;
    tapa().then(function () {
      if (navega(url)) quieta().then(destapa);
    });
  };

  // Llegada tras una recarga: la pantalla empieza tapada y se destapa cuando la página está lista
  var venia = false; try { venia = sessionStorage.getItem(KEY) === "1"; sessionStorage.removeItem(KEY); } catch (e) {}
  if (venia && !reduce && Element.prototype.animate) {
    activo = true;
    var arranca = function () { crea().classList.add("on", "tapado"); (document.readyState === "complete" ? Promise.resolve() : new Promise(function (ok) { addEventListener("load", ok, { once: true }); })).then(quieta).then(destapa); };
    if (document.body) arranca(); else document.addEventListener("DOMContentLoaded", arranca, { once: true });
  }
})();
