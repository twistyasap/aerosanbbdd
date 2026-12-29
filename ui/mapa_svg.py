"""Mapa fijo de Santiago dibujado en SVG: la comuna se levanta al pasar el mouse y el clic se envía a Python.

La geometría (contornos) va en el HTML del componente y se registra una sola vez; en cada recarga
solo viajan los colores y textos de cada comuna.
"""
import math
from html import escape

import streamlit as st

from data.comunas_geo import AEROSAN_LAT, AEROSAN_LON, cargar_geojson

# Solo se dibujan comunas completas (sin recortes en el borde): las que caben enteras en este recuadro
# de Gran Santiago. Las comunas rurales grandes (Lampa, Colina, Paine, Lo Barnechea…) quedan fuera.
_CAJA = (-70.96, -70.425, -33.76, -33.315)  # lon mín, lon máx, lat mín, lat máx


def _comunas_visibles() -> list[dict]:
    lon0, lon1, lat0, lat1 = _CAJA
    salida = []
    for f in cargar_geojson()["features"]:
        anillo = f["geometry"]["coordinates"][0]
        if all(lon0 <= x <= lon1 and lat0 <= y <= lat1 for x, y in anillo):
            salida.append(f)
    return salida


_VISIBLES = _comunas_visibles()
COMUNAS_DIBUJADAS = frozenset(f["properties"]["nombre"] for f in _VISIBLES)
_lons = [x for f in _VISIBLES for x, _ in f["geometry"]["coordinates"][0]]
_lats = [y for f in _VISIBLES for _, y in f["geometry"]["coordinates"][0]]
_MARGEN = 0.006  # deja aire para que la comuna levantada y su sombra no se corten
LON0, LON1 = min(_lons) - _MARGEN, max(_lons) + _MARGEN
LAT0, LAT1 = min(_lats) - _MARGEN, max(_lats) + _MARGEN
ANCHO = 1000
_COS = math.cos(math.radians((LAT0 + LAT1) / 2))
_K = ANCHO / ((LON1 - LON0) * _COS)
ALTO = round((LAT1 - LAT0) * _K)


def _xy(lon: float, lat: float) -> tuple[float, float]:
    return (lon - LON0) * _COS * _K, (LAT1 - lat) * _K


def _area(pts) -> float:
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:]))) / 2


def _etiqueta(nombre: str) -> list[str]:
    nombre = nombre.replace("Pedro Aguirre Cerda", "P. Aguirre Cerda")
    partes = nombre.split()
    if len(nombre) > 11 and len(partes) > 1:
        mitad = (len(partes) + 1) // 2
        return [" ".join(partes[:mitad]), " ".join(partes[mitad:])]
    return [nombre]


def _geometria() -> tuple[str, str]:
    """Devuelve (paths, etiquetas) en SVG para todas las comunas."""
    paths, textos = [], []
    for f in _VISIBLES:
        nombre = f["properties"]["nombre"]
        pts = [_xy(lon, lat) for lon, lat in f["geometry"]["coordinates"][0]]
        d = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z"
        n = escape(nombre, quote=True)
        paths.append(f'<path class="com" data-n="{n}" d="{d}"/>')

        cx, cy = _xy(f["properties"]["lon"], f["properties"]["lat"])  # etiqueta en el centro de la comuna
        tam = max(12.5, min(19.0, math.sqrt(_area(pts)) / 7.5))
        lineas = _etiqueta(nombre)
        y0 = cy - (len(lineas) - 1) * tam * 0.55
        tspans = "".join(
            f'<tspan x="{cx:.1f}" y="{y0 + i * tam * 1.1:.1f}">{escape(t)}</tspan>' for i, t in enumerate(lineas)
        )
        textos.append(f'<text class="lbl" data-n="{n}" style="font-size:{tam:.1f}px">{tspans}</text>')
    return "".join(paths), "".join(textos)


_ax, _ay = _xy(AEROSAN_LON, AEROSAN_LAT)
_PATHS, _TEXTOS = _geometria()

HTML = f"""
<div class="mapa-root">
  <svg class="mapa" viewBox="0 0 {ANCHO} {ALTO}" preserveAspectRatio="xMidYMid meet" role="img"
       aria-label="Mapa de comunas de Santiago">
    <defs>
      <filter id="sombra" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="10" stdDeviation="8" flood-color="#0F2B46" flood-opacity="0.35"/>
      </filter>
    </defs>
    <g class="capa-comunas">{_PATHS}</g>
    <path class="seleccion" d=""/>
    <path class="levantada" d="" filter="url(#sombra)"/>
    <g class="capa-textos">{_TEXTOS}</g>
    <g class="aerosan" transform="translate({_ax:.1f},{_ay:.1f})">
      <circle r="13" class="halo"/>
      <path d="M0,-9 L2.6,-2.8 L9.2,-2.8 L3.9,1.2 L5.9,7.8 L0,3.9 L-5.9,7.8 L-3.9,1.2 L-9.2,-2.8 L-2.6,-2.8Z"/>
      <text y="27">Aerosan</text>
    </g>
  </svg>
  <div class="tip" hidden><div class="tip-t"></div><div class="tip-l"></div></div>
  <div class="leyenda">
    <span class="ley-tit"></span>
    <span class="ley-min"></span><span class="ley-barra"></span><span class="ley-max"></span>
    <span class="ley-sin"><i></i>Sin datos</span>
    <span class="ley-ayuda">Haz clic en una comuna para ver sus direcciones</span>
  </div>
</div>
"""

CSS = """
.mapa-root { position: relative; font-family: Manrope, "Segoe UI", system-ui, sans-serif; color: #0F2B46; }
.mapa { width: 100%; height: auto; display: block; overflow: visible; }
.com { fill: #EEF1F4; stroke: #FFFFFF; stroke-width: 1.4; cursor: pointer; transition: fill .25s ease; }
.com:hover { stroke-width: 2; }
.levantada { fill: none; stroke: #FFFFFF; stroke-width: 2.5; pointer-events: none; opacity: 0;
  transform-box: fill-box; transform-origin: center;
  transition: transform .22s cubic-bezier(.2,.8,.3,1.2), opacity .15s ease; }
.levantada.on { opacity: 1; transform: translateY(-7px) scale(1.045); }
.seleccion { fill: none; stroke: #0F2B46; stroke-width: 3.2; stroke-linejoin: round; pointer-events: none; }
.lbl { font-weight: 600; letter-spacing: .01em; fill: #0F2B46; text-anchor: middle; dominant-baseline: middle;
  paint-order: stroke; stroke: rgba(255,255,255,.85); stroke-width: 3.2px; stroke-linejoin: round;
  pointer-events: none; transition: transform .22s cubic-bezier(.2,.8,.3,1.2); }
.lbl.oscuro { fill: #FFFFFF; stroke: rgba(14,61,126,.55); }
.lbl.arriba { transform: translateY(-7px); font-weight: 800; }
.aerosan { pointer-events: none; }
.aerosan path { fill: #f47230; stroke: #FFFFFF; stroke-width: 1.5; }
.aerosan .halo { fill: rgba(255,255,255,.75); }
.aerosan text { font-size: 15px; font-weight: 800; text-anchor: middle; fill: #0F2B46;
  paint-order: stroke; stroke: #FFFFFF; stroke-width: 3.5px; }
.tip { position: absolute; z-index: 5; pointer-events: none; min-width: 190px; max-width: 290px;
  background: #FFFFFF; border: 1px solid #D4E7F4; border-left: 4px solid #0284C7; border-radius: 10px;
  padding: 10px 12px; box-shadow: 0 10px 24px rgba(15,43,70,.16); font-size: 13px; line-height: 1.45; }
.tip-t { font-weight: 800; font-size: 15px; margin-bottom: 4px; }
.tip-l div { color: #33506B; }
.tip-l b { color: #0F2B46; }
.leyenda { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; font-size: 12.5px; color: #5B7186;
  margin-top: 6px; }
.ley-tit { font-weight: 700; color: #0F2B46; }
.ley-barra { width: 150px; height: 10px; border-radius: 5px; display: inline-block; }
.ley-sin i { display: inline-block; width: 14px; height: 10px; border-radius: 3px; background: #EEF1F4;
  border: 1px solid #D4E7F4; margin-right: 5px; vertical-align: -1px; }
.ley-ayuda { margin-left: auto; color: #0369A1; font-weight: 600; }
"""

JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector('.mapa-root');
  if (!root || !data) return;
  // Si la página se recarga con datos nuevos, se quitan los eventos anteriores antes de poner los nuevos
  if (root._limpiar) root._limpiar();
  const svg = root.querySelector('svg');
  const lev = root.querySelector('.levantada');
  const sel = root.querySelector('.seleccion');
  const tip = root.querySelector('.tip');
  const comunas = data.comunas || {};

  root.querySelectorAll('.com').forEach((p) => {
    const c = comunas[p.dataset.n];
    p.style.fill = c ? c.color : '#EEF1F4';
  });
  root.querySelectorAll('.lbl').forEach((t) => {
    const c = comunas[t.dataset.n];
    t.classList.toggle('oscuro', !!(c && c.oscuro));
  });
  const elegido = data.seleccion ? root.querySelector(`.com[data-n="${CSS.escape(data.seleccion)}"]`) : null;
  sel.setAttribute('d', elegido ? elegido.getAttribute('d') : '');

  const ley = data.leyenda || {};
  root.querySelector('.ley-tit').textContent = ley.titulo || '';
  root.querySelector('.ley-min').textContent = ley.min || '';
  root.querySelector('.ley-max').textContent = ley.max || '';
  root.querySelector('.ley-barra').style.background = ley.gradiente || '';

  let actual = null;
  const mostrar = (p, ev) => {
    if (actual !== p) {
      actual = p;
      lev.classList.remove('on');
      lev.setAttribute('d', p.getAttribute('d'));
      lev.style.fill = getComputedStyle(p).fill;
      void lev.getBBox();
      requestAnimationFrame(() => lev.classList.add('on'));
      root.querySelectorAll('.lbl.arriba').forEach((t) => t.classList.remove('arriba'));
      const t = root.querySelector(`.lbl[data-n="${CSS.escape(p.dataset.n)}"]`);
      if (t) t.classList.add('arriba');
      const c = comunas[p.dataset.n];
      tip.querySelector('.tip-t').textContent = p.dataset.n;
      const cont = tip.querySelector('.tip-l');
      cont.replaceChildren();
      (c ? c.lineas : [['', 'Sin datos con los filtros actuales']]).forEach(([k, v]) => {
        const div = document.createElement('div');
        if (k) { const b = document.createElement('b'); b.textContent = k + ': '; div.appendChild(b); }
        div.appendChild(document.createTextNode(v));
        cont.appendChild(div);
      });
      tip.hidden = false;
    }
    const r = root.getBoundingClientRect();
    let x = ev.clientX - r.left + 16, y = ev.clientY - r.top + 16;
    if (x + tip.offsetWidth > r.width) x = ev.clientX - r.left - tip.offsetWidth - 16;
    if (y + tip.offsetHeight > r.height) y = ev.clientY - r.top - tip.offsetHeight - 16;
    tip.style.left = x + 'px';
    tip.style.top = y + 'px';
  };
  const ocultar = () => {
    actual = null;
    lev.classList.remove('on');
    root.querySelectorAll('.lbl.arriba').forEach((t) => t.classList.remove('arriba'));
    tip.hidden = true;
  };
  const alMover = (ev) => {
    const p = ev.target.closest && ev.target.closest('.com');
    if (p) mostrar(p, ev); else ocultar();
  };
  const alClic = (ev) => {
    const p = ev.target.closest && ev.target.closest('.com');
    if (p && comunas[p.dataset.n]) setTriggerValue('clic', p.dataset.n);
  };
  svg.addEventListener('mousemove', alMover);
  svg.addEventListener('mouseleave', ocultar);
  svg.addEventListener('click', alClic);
  root._limpiar = () => {
    svg.removeEventListener('mousemove', alMover);
    svg.removeEventListener('mouseleave', ocultar);
    svg.removeEventListener('click', alClic);
    ocultar();
    root._limpiar = null;
  };
  return root._limpiar;
}
"""

_componente = st.components.v2.component("aerosan_mapa_comunas", html=HTML, css=CSS, js=JS)


def clic_de(key: str) -> str | None:
    """Comuna clicada en el mapa `key` (para usar dentro del callback on_clic)."""
    v = st.session_state.get(key)
    if v is None:
        return None
    return v.get("clic") if hasattr(v, "get") else getattr(v, "clic", None)


def mapa_comunas(comunas: dict, leyenda: dict, seleccion: str | None, key: str, on_clic=None) -> str | None:
    """comunas: {nombre: {"color", "oscuro", "lineas": [[etiqueta, valor], ...]}}.
    `on_clic` se ejecuta antes de recargar la página; ahí `clic_de(key)` entrega la comuna clicada."""
    res = _componente(
        key=key,
        data={"comunas": comunas, "leyenda": leyenda, "seleccion": seleccion},
        on_clic_change=on_clic or (lambda: None),
    )
    return getattr(res, "clic", None)
