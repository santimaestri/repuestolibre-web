// Mide los clics que salen de la web hacia Mercado Libre (la venta termina allá).
// Evento de Google Analytics 4: «clic_mercadolibre», con el MLA, la página y el texto del botón.
// Para prenderlo: poner el ID de medición (G-XXXXXXX) en ID. Vacío = no hace nada.
(function () {
  var ID = "G-6TQW4MQYC9";
  if (!ID) return;
  window.dataLayer = window.dataLayer || [];
  function gtag() { dataLayer.push(arguments); }
  window.gtag = gtag;
  gtag("js", new Date());
  gtag("config", ID);
  var s = document.createElement("script");
  s.async = true;
  s.src = "https://www.googletagmanager.com/gtag/js?id=" + ID;
  document.head.appendChild(s);

  function medir(e) {
    if (e.type === "auxclick" && e.button !== 1) return; // sólo la rueda del mouse
    var a = e.target.closest && e.target.closest('a[href*="mercadolibre.com"]');
    if (!a) return;
    var m = a.href.match(/MLA-?(\d+)/i);
    gtag("event", "clic_mercadolibre", {
      destino: m ? "publicacion" : "tienda",
      mla: m ? "MLA" + m[1] : "",
      pagina: location.pathname,
      boton: (a.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60),
      transport_type: "beacon"
    });
  }
  document.addEventListener("click", medir, true);
  document.addEventListener("auxclick", medir, true);
})();
