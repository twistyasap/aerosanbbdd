// Los números "cuentan" hasta su valor: métricas, etiquetas, textos cortos y valores sobre los gráficos.
(() => {
  if (window.__contadorAerosan) return;
  window.__contadorAerosan = true;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const DURACION = 1100;
  const METRICAS = '[data-testid="stMetricValue"], [data-testid="stMetricDelta"]';
  const TEXTOS = '[data-testid="stCaptionContainer"], .stMarkdownBadge';
  const GRAFICOS = ".js-plotly-plot";
  const TEXTO_GRAFICO = ".bartext, .heatmap-label, .textpoint text";
  // 12.345 | 12,5 | 1234. No toca fechas, horas ni códigos (26-12-2025, 08:30, A320).
  // Ojo: st.html descarta el script si contiene "<" pegado a "!", "/" o una letra; por eso va partido.
  const NUMERO = new RegExp("(?<" + String.raw`![\p{L}\d.,:\/\-])(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?![\d:\/\-]|[.,]\d)`, "gu");
  const ANIO = /^(19|20)\d\d$/;

  const nodos = new WeakMap();    // nodo de texto -> {final, ultimo, valores}
  const graficos = new WeakMap(); // gráfico -> {clave, inicio}

  function leer(txt) {
    const dec = txt.match(/[.,](\d{1,2})$/);
    const entero = dec ? txt.slice(0, -dec[0].length) : txt;
    return {
      valor: Number(entero.replace(/[.,]/g, "") + (dec ? "." + dec[1] : "")),
      decimales: dec ? dec[1].length : 0,
      sepDec: dec ? dec[0][0] : "",
      sepMil: (entero.match(/[.,]/) || [""])[0],
    };
  }
  function escribir(v, f) {
    const [ent, dec] = v.toFixed(f.decimales).split(".");
    return (f.sepMil ? ent.replace(/\B(?=(\d{3})+$)/g, f.sepMil) : ent) + (dec ? f.sepDec + dec : "");
  }
  const actual = (nodo) => {
    const e = nodos.get(nodo);
    return e && nodo.nodeValue === e.ultimo ? e.final : nodo.nodeValue;
  };

  function animar(nodo, omitirAnios, inicio = performance.now()) {
    const previo = nodos.get(nodo);
    if (previo && nodo.nodeValue === previo.ultimo) return; // ya contado o contando
    const final = nodo.nodeValue;
    const partes = [];
    // Streamlit parte textos como "01:57" en dos nodos: se mira también el carácter vecino
    const vecino = (n, pos) => (n && n.nodeType === Node.TEXT_NODE ? n.nodeValue.at(pos) || "" : "");
    const antes = vecino(nodo.previousSibling, -1);
    for (const m of (antes + final + vecino(nodo.nextSibling, 0)).matchAll(NUMERO)) {
      const i = m.index - antes.length;
      if (i < 0 || i + m[0].length > final.length || (omitirAnios && ANIO.test(m[0]))) continue;
      partes.push({ i, largo: m[0].length, ...leer(m[0]) });
    }
    const estado = { final, ultimo: final, valores: partes.map((p) => p.valor) };
    nodos.set(nodo, estado);
    if (!partes.length || document.hidden) return;
    // Si el número cambió por un filtro, cuenta desde el valor anterior; si es nuevo, desde cero
    const desde = previo && previo.valores.length === partes.length ? previo.valores : partes.map(() => 0);

    const paso = (ahora) => {
      if (nodos.get(nodo) !== estado || nodo.nodeValue !== estado.ultimo) return; // Streamlit puso otro valor
      const t = Math.min(Math.max((ahora - inicio) / DURACION, 0), 1);
      const k = 1 - Math.pow(1 - t, 3);
      let txt = final;
      if (t < 1) {
        txt = "";
        let pos = 0;
        partes.forEach((p, n) => {
          txt += final.slice(pos, p.i) + escribir(desde[n] + (p.valor - desde[n]) * k, p);
          pos = p.i + p.largo;
        });
        txt += final.slice(pos);
      }
      if (txt !== estado.ultimo) { estado.ultimo = txt; nodo.nodeValue = txt; }
      if (t < 1) requestAnimationFrame(paso);
    };
    paso(performance.now());
  }

  function textosDe(el) {
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const salida = [];
    while (w.nextNode()) salida.push(w.currentNode);
    return salida;
  }

  function animarGrafico(gd) {
    const lista = [...gd.querySelectorAll(TEXTO_GRAFICO)].flatMap(textosDe);
    if (!lista.length) return;
    const clave = lista.map(actual).join("|");
    let g = graficos.get(gd);
    // Plotly redibuja al cambiar de tamaño: con los mismos datos se sigue la cuenta, no se reinicia
    if (!g || g.clave !== clave) graficos.set(gd, (g = { clave, inicio: performance.now() }));
    if (performance.now() - g.inicio < DURACION) lista.forEach((n) => animar(n, false, g.inicio));
  }

  function procesar(el) {
    if (el.matches(GRAFICOS)) animarGrafico(el);
    else textosDe(el).forEach((n) => animar(n, el.matches(TEXTOS)));
  }

  // Lo que está fuera de la pantalla (o en otra pestaña) cuenta recién cuando se ve
  const visibles = new WeakSet();
  const observados = new WeakSet();
  const vista = new IntersectionObserver((entradas) => entradas.forEach((e) => {
    if (e.isIntersecting) { visibles.add(e.target); procesar(e.target); } else visibles.delete(e.target);
  }));
  function revisar() {
    document.querySelectorAll(`${METRICAS}, ${TEXTOS}, ${GRAFICOS}`).forEach((el) => {
      if (!observados.has(el)) {
        observados.add(el);
        vista.observe(el);
        const r = el.getBoundingClientRect();
        if (r.width && r.bottom > 0 && r.top < innerHeight) visibles.add(el);
      }
      if (visibles.has(el)) procesar(el);
    });
  }
  // Solo se revisa cuando el cambio no viene de la propia cuenta
  new MutationObserver((cambios) => {
    if (cambios.some((c) => c.type !== "characterData" || nodos.get(c.target)?.ultimo !== c.target.nodeValue)) revisar();
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
  revisar();
})();
