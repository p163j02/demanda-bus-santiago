"use strict";
const $ = (id) => document.getElementById(id);
// La primera serie es el modelo final (GB + 2023): violeta de Data Science y línea continua gruesa.
const colores = ["#6D28D9", "#087c79", "#ba642d", "#9a8fc7", "#397da6"];
const patrones = ["none", "12 4", "2 4", "10 4 2 4", "10 3 2 3 2 3"];
const estilos = ["línea continua violeta", "trazos largos", "punteado", "trazo y punto", "trazo y dos puntos"];
const formato = new Intl.NumberFormat("es-CL", { maximumFractionDigits: 2 });
const firmado = new Intl.NumberFormat("es-CL", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const mostrar = (valor, sufijo = "") => valor == null ? "—" : `${formato.format(valor)}${sufijo}`;
let meta = null;
let perfilActual = null;
let solicitud = 0;

async function api(ruta) {
  const respuesta = await fetch(ruta, { headers: { Accept: "application/json" } });
  if (!respuesta.ok) throw new Error(`No se pudieron leer los resultados (HTTP ${respuesta.status}).`);
  return respuesta.json();
}

function opciones(id, valores) {
  $(id).replaceChildren(...valores.map((valor) => {
    const option = document.createElement("option");
    option.value = valor;
    option.textContent = valor;
    return option;
  }));
}

function filaTabla(valores, ganadora = false, encabezados = false) {
  const tr = document.createElement("tr");
  if (ganadora) tr.className = "winner";
  valores.forEach((valor, indice) => {
    const celda = document.createElement(encabezados || indice === 0 ? "th" : "td");
    if (celda.tagName === "TH") celda.scope = encabezados ? "col" : "row";
    celda.textContent = valor;
    tr.append(celda);
  });
  return tr;
}

function svgNodo(tag, atributos, texto) {
  const nodo = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

function dibujarPerfil(perfil, version) {
  const svg = $("perfil-grafico");
  svg.replaceChildren(
    svgNodo("title", { id: "grafico-titulo" }, `Perfil ${perfil.periodo}, ${perfil.sector}, ${version}`),
    svgNodo("desc", { id: "grafico-descripcion" }, "Observado y cuatro predicciones por media hora. Las ausencias interrumpen las líneas; tabla de valores debajo.")
  );
  const series = [{ nombre: "Observado", color: "#17313b", patron: "none", estilo: "línea continua", valores: perfil.franjas.map((f) => f.observado) },
    ...meta.metodos.map((m, i) => ({ nombre: m, color: colores[i], patron: patrones[i], estilo: estilos[i], valores: perfil.franjas.map((f) => f.predicciones[version][m]) }))];
  const maximo = Math.max(1, ...series.flatMap((s) => s.valores.filter((v) => v != null))) * 1.08;
  const x = (i) => 76 + i * 900 / 47;
  const y = (v) => 278 - v * 246 / maximo;
  svg.append(svgNodo("text", { x: 76, y: 15 }, "Subidas · promedio laboral sectorial"));
  for (let i = 0; i <= 4; i++) {
    const valor = maximo * i / 4;
    svg.append(svgNodo("line", { x1: 76, x2: 976, y1: y(valor), y2: y(valor), stroke: "#d9e4e7" }));
    svg.append(svgNodo("text", { x: 65, y: y(valor) + 4, "text-anchor": "end" }, formato.format(Math.round(valor))));
  }
  for (const i of [0, 8, 16, 24, 32, 40, 47]) {
    svg.append(svgNodo("text", { x: x(i), y: 302, "text-anchor": "middle" }, perfil.franjas[i].media_hora));
  }
  svg.append(svgNodo("text", { x: 526, y: 325, "text-anchor": "middle" }, "Hora del día"));
  // El observado se dibuja al final para mantenerlo visible cuando coincide con un modelo.
  for (const serie of [...series.slice(1), series[0]]) {
    let ruta = "";
    let continuidad = false;
    serie.valores.forEach((valor, i) => {
      if (valor == null) { continuidad = false; return; }
      ruta += `${continuidad ? "L" : "M"}${x(i)} ${y(valor)} `;
      continuidad = true;
    });
    svg.append(svgNodo("path", { d: ruta, fill: "none", stroke: serie.color,
      "stroke-width": serie.nombre === "Observado" ? 2.8 : serie.nombre === meta.metodos[0] ? 2.4 : 1.8,
      "stroke-dasharray": serie.patron,
      "data-serie": serie.nombre }));
    // Los puntos permiten ver observaciones aisladas entre dos huecos.
    serie.valores.forEach((valor, i) => {
      if (valor != null) svg.append(svgNodo("circle", { cx: x(i), cy: y(valor), r: 1.8, fill: serie.color }));
    });
  }
  $("leyenda").replaceChildren(...series.map((s) => {
    const item = document.createElement("li");
    item.className = "legend-item";
    const swatch = svgNodo("svg", { class: "swatch", viewBox: "0 0 40 8", "aria-hidden": "true" });
    swatch.append(svgNodo("line", { x1: 0, x2: 40, y1: 4, y2: 4, stroke: s.color,
      "stroke-width": 2, "stroke-dasharray": s.patron }));
    const estilo = document.createElement("span");
    estilo.className = "sr-only";
    estilo.textContent = `, ${s.estilo}`;
    item.append(swatch, document.createTextNode(s.nombre), estilo);
    return item;
  }));
}

function renderPerfil() {
  const perfil = perfilActual;
  const version = $("version").value;
  dibujarPerfil(perfil, version);
  const incompletas = perfil.franjas.filter((f) => !f.cobertura_completa).length;
  $("perfil-nota").textContent = `${perfil.periodo} · ${perfil.sector} · ${version}. ${incompletas} franjas con objetivo incompleto. Los huecos no son ceros; pueden existir predicciones sin un observado evaluable.`;
  $("franjas-caption").textContent = `${perfil.periodo} · ${perfil.sector} · ${version}; — significa dato no disponible.`;
  $("franjas-head").replaceChildren(filaTabla(["Franja", "Observado", ...meta.metodos, "Objetivo completo", "Antecedentes", "Clave común III/IV"], false, true));
  $("franjas-body").replaceChildren(...perfil.franjas.map((f) => filaTabla([
    f.media_hora, mostrar(f.observado), ...meta.metodos.map((m) => mostrar(f.predicciones[version][m])),
    f.cobertura_completa ? "Sí" : "No", f.n_antecedentes, f.clave_comun ? "Sí" : "No"
  ])));
}

function renderEvaluacion(evaluacion) {
  const iv = evaluacion.metricas.filter((m) => m.version === meta.versiones[0]);
  const ranking = iv.filter((m) => m.WAPE_pct != null).sort((a, b) => a.WAPE_pct - b.WAPE_pct || a.MAE - b.MAE);
  const mejor = ranking[0];
  const c = evaluacion.cobertura;
  const conjunto = $("conjunto").checked;
  $("alcance-metricas").textContent = conjunto
    ? "Alcance: ambos cortes y ambos sectores. La selección del gráfico no cambia estas métricas."
    : `Alcance: ${evaluacion.periodo} · ${evaluacion.sector}. Solo el perfil seleccionado.`;
  $("mejor-wape").textContent = mostrar(mejor?.WAPE_pct, " %");
  $("mejor-metodo").textContent = mejor?.metodo ?? "Sin soporte evaluable";
  $("mejor-mae").textContent = mostrar(mejor?.MAE);
  $("cobertura").textContent = mostrar(c.cobertura_pct, " %");
  $("soporte").textContent = `${c.n_evaluadas} de ${c.n_total} claves nominales`;
  $("metricas-body").replaceChildren(...iv.map((m) => {
    const anterior = evaluacion.metricas.find((a) => a.version === meta.versiones[1] && a.metodo === m.metodo);
    const delta = m.WAPE_pct != null && anterior.WAPE_pct != null ? m.WAPE_pct - anterior.WAPE_pct : null;
    return filaTabla([m.metodo, mostrar(m.WAPE_pct, " %"), mostrar(anterior.WAPE_pct, " %"),
      delta == null ? "—" : `${firmado.format(delta)} pp`, mostrar(m.MAE), mostrar(m.sesgo_pct, " %")], m.metodo === mejor?.metodo);
  }));
  $("hallazgo").textContent = `${c.n_completas} objetivos completos; ${c.n_incompletas} incompletos y ${c.n_completas_fuera_comparacion} completos fuera de comparación (${c.n_completas_sin_historia} sin historia). ` +
    (conjunto
      ? (meta.modelo_final
        ? `Modelo final: Gradient Boosting entrenado con historial ${meta.modelo_final.historial}, WAPE ${mostrar(meta.modelo_final.WAPE_pct, " %")} (${firmado.format(meta.modelo_final.dif_vs_ganador_numerico_pp)} pp frente a ${meta.ganador_numerico}, IC 95 % [${firmado.format(meta.modelo_final.dif_IC95[0])}; ${firmado.format(meta.modelo_final.dif_IC95[1])}]). Los otros métodos usan solo los cuatro cortes 2024–2026; el modelo final no tiene versión III.`
        : `La elección académica conjunta registrada es ${meta.eleccion_academica}. Una victoria en un corte no demuestra estabilidad futura.`)
      : "El ganador de esta selección puede diferir del conjunto. No se elige un modelo basándose solo en su mejor corte.") +
    " La diferencia III/IV no aísla el efecto del filtro laboral: también cambiaron parámetros y escalado.";
}

function renderEstabilidad(evaluaciones) {
  $("estabilidad-head").replaceChildren(filaTabla(["Corte", ...meta.metodos, "Claves comunes"], false, true));
  $("estabilidad-body").replaceChildren(...evaluaciones.map((e) => filaTabla([
    e.periodo, ...meta.metodos.map((m) => mostrar(e.metricas?.find((r) => r.version === meta.versiones[0] && r.metodo === m).WAPE_pct, " %")),
    e.cobertura ? `${e.cobertura.n_evaluadas} / ${e.cobertura.n_total}` : "No disponible"
  ])));
  const faltantes = evaluaciones.filter((e) => !e.metricas).map((e) => e.periodo);
  $("estabilidad-estado").hidden = faltantes.length === 0;
  $("estabilidad-estado").textContent = `No se pudo cargar estabilidad para: ${faltantes.join(", ")}. Reintente recargando la página.`;
}

async function cargar() {
  const actual = ++solicitud;
  $("estado").hidden = false;
  $("estado").textContent = "Cargando resultados auditados…";
  $("error").hidden = true;
  $("dashboard").setAttribute("aria-busy", "true");
  try {
    if (!meta) {
      const nuevaMeta = await api("/api/cortes");
      if (actual !== solicitud) return;
      meta = nuevaMeta;
      opciones("periodo", meta.cortes);
      $("periodo").value = meta.cortes.at(-1);
      opciones("sector", meta.sectores);
      opciones("version", meta.versiones);
      $("fuentes").replaceChildren(...meta.fuentes.map((f) => {
        const item = document.createElement("li");
        const hash = document.createElement("code");
        hash.textContent = f.sha256;
        item.append(document.createTextNode(`${f.archivo} · SHA-256: `), hash);
        return item;
      }));
    }
    const params = new URLSearchParams({ periodo: $("periodo").value, sector: $("sector").value });
    const evaluacionUrl = $("conjunto").checked ? "/api/evaluacion" : `/api/evaluacion?${params}`;
    const [perfil, evaluacion, ...porCorte] = await Promise.all([
      api(`/api/perfil?${params}`), api(evaluacionUrl),
      ...meta.cortes.map((c) => api(`/api/evaluacion?${new URLSearchParams({ periodo: c })}`).catch(() => ({ periodo: c })))
    ]);
    if (actual !== solicitud) return;
    perfilActual = perfil;
    renderPerfil();
    renderEvaluacion(evaluacion);
    renderEstabilidad(porCorte);
    $("dashboard").hidden = false;
    $("estado").textContent = "Resultados cargados. Datos retrospectivos; las ausencias se conservan.";
  } catch (error) {
    if (actual !== solicitud) return;
    $("dashboard").hidden = true;
    $("error-texto").textContent = `${error.message} Compruebe que la API esté iniciada y vuelva a intentar.`;
    $("error").hidden = false;
    $("estado").textContent = "No se pudieron cargar los datos.";
  } finally {
    if (actual === solicitud) $("dashboard").setAttribute("aria-busy", "false");
  }
}

$("filtros").addEventListener("submit", (event) => event.preventDefault());
$("periodo").addEventListener("change", cargar);
$("sector").addEventListener("change", cargar);
$("conjunto").addEventListener("change", cargar);
$("version").addEventListener("change", () => { if (perfilActual) renderPerfil(); });
$("reintentar").addEventListener("click", cargar);
cargar();
