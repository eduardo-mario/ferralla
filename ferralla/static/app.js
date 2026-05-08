const API = "";

// ─── Tabs ───
document.querySelectorAll(".nav-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach(t => t.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  });
});

// ─── Results tabs ───
document.querySelectorAll(".res-tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".res-tab").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".res-content").forEach(t => t.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("res-" + btn.dataset.res).classList.add("active");
  });
});

// ─── Dropzone ───
const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");

dropzone.addEventListener("click", () => fileInput.click());
dropzone.addEventListener("dragover", e => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", e => { e.preventDefault(); dropzone.classList.remove("dragover"); handleFile(e.dataTransfer.files[0]); });
fileInput.addEventListener("change", () => { if (fileInput.files[0]) handleFile(fileInput.files[0]); });

async function handleFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("normativa", document.getElementById("upload-normativa").value);

  const progress = document.getElementById("upload-progress");
  progress.hidden = false;

  try {
    const res = await fetch(API + "/api/upload", { method: "POST", body: formData });
    const data = await res.json();
    progress.hidden = true;

    if (data.resultado) {
      mostrarResultados(data.resultado);
    } else if (data.barras) {
      // Build a ProcesarInput from the imported data
      const procesarData = {
        obra: file.name, normativa: document.getElementById("upload-normativa").value,
        barras: data.barras.map(b => ({
          marca: b.marca, codigo_forma: b.forma?.codigo || "00",
          dimensiones: b.forma?.segmentos || b.dimensiones || [b.desarrollo_mm || 1000],
          diametro: b.diametro, acero: b.acero || "B500SD",
          cantidad: b.cantidad, recubrimiento: b.recubrimiento || 20,
          separacion: b.separacion, ubicacion: b.ubicacion || "",
        }))
      };
      const res2 = await fetch(API + "/api/procesar", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(procesarData)
      });
      mostrarResultados(await res2.json());
    }
  } catch (e) {
    progress.hidden = true;
    setStatus("Error: " + e.message, true);
  }
}

// ─── Manual input ───
let barraCount = 0;
const FORMAS = [
  {c:"00",n:"Recta"},{c:"01",n:"L / Esquadra"},{c:"02",n:"U / Balcón"},{c:"03",n:"Z / Quebrada"},
  {c:"04",n:"Estribo cerrado"},{c:"05",n:"Estribo 5 lados"},{c:"06",n:"Horquilla"},{c:"07",n:"Redondo/Zuncho"},
  {c:"08",n:"Gancho 180°"},{c:"09",n:"Omega"},{c:"10",n:"Ménsula larga"},{c:"11",n:"Estribo U patillas"},
];

document.getElementById("add-barra-btn").addEventListener("click", addBarraCard);
for (let i = 0; i < 3; i++) addBarraCard();

function addBarraCard(data) {
  barraCount++;
  const id = barraCount;
  const div = document.createElement("div");
  div.className = "barra-card";
  div.id = "barra-" + id;
  div.innerHTML = `
    <span style="font-weight:600;font-size:13px;color:#3b82f6;" id="bc-marca-${id}">B${String(id).padStart(2,"0")}</span>
    <div class="field"><label>Forma</label>
      <select id="bc-forma-${id}">${FORMAS.map(f => `<option value="${f.c}" ${data && data.codigo_forma===f.c?"selected":""}>${f.c} ${f.n}</option>`).join("")}</select></div>
    <div class="field"><label>Dimensiones (mm)</label>
      <input type="text" id="bc-dims-${id}" value="${data ? data.dimensiones.join(",") : "1000"}" style="width:120px"></div>
    <div class="field"><label>Ø (mm)</label>
      <input type="number" id="bc-dia-${id}" value="${data ? data.diametro : 12}" min="4" max="40" style="width:60px"></div>
    <div class="field"><label>Acero</label>
      <select id="bc-acero-${id}"><option value="B500SD" ${data && data.acero==="B500SD"?"selected":""}>B500SD</option>
      <option value="B500T" ${data && data.acero==="B500T"?"selected":""}>B500T</option>
      <option value="B400S" ${data && data.acero==="B400S"?"selected":""}>B400S</option></select></div>
    <div class="field"><label>Cantidad</label>
      <input type="number" id="bc-cant-${id}" value="${data ? data.cantidad : 1}" min="1" style="width:60px"></div>
    <div class="field"><label>Recub.</label>
      <input type="number" id="bc-rec-${id}" value="${data ? data.recubrimiento : 20}" style="width:50px"></div>
    <div class="field"><label>Ubicación</label>
      <input type="text" id="bc-ubic-${id}" value="${data ? data.ubicacion : ""}" style="width:120px"></div>
    <button class="btn btn-danger" onclick="document.getElementById('barra-${id}').remove()" style="padding:4px 10px">✕</button>
  `;
  document.getElementById("barras-list").appendChild(div);
}

document.getElementById("manual-procesar").addEventListener("click", async () => {
  const cards = document.querySelectorAll(".barra-card");
  const barras = [];
  cards.forEach(card => {
    const id = card.id.replace("barra-", "");
    const dims = document.getElementById("bc-dims-" + id).value.split(",").map(Number);
    const cant = parseInt(document.getElementById("bc-cant-" + id).value) || 1;
    const dia = parseInt(document.getElementById("bc-dia-" + id).value) || 12;
    const marca = document.getElementById("bc-marca-" + id).textContent;
    barras.push({
      marca, codigo_forma: document.getElementById("bc-forma-" + id).value,
      dimensiones: dims, diametro: dia,
      acero: document.getElementById("bc-acero-" + id).value,
      cantidad: cant, recubrimiento: parseInt(document.getElementById("bc-rec-" + id).value) || 20,
      ubicacion: document.getElementById("bc-ubic-" + id).value,
    });
  });

  const data = {
    obra: document.getElementById("obra-name").value || "Obra",
    normativa: document.getElementById("manual-normativa").value,
    barras,
  };

  setStatus("Procesando...");
  try {
    const res = await fetch(API + "/api/procesar", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data)
    });
    mostrarResultados(await res.json());
    setStatus("OK");
  } catch (e) {
    setStatus("Error: " + e.message, true);
  }
});

// ─── Results display ───
function mostrarResultados(data) {
  const results = document.getElementById("results");
  results.hidden = false;
  results.scrollIntoView({ behavior: "smooth" });

  // Resumen
  document.getElementById("res-resumen").innerHTML = `
    <div class="card-grid">
      <div class="card"><div class="num">${data.total_kg}</div><div class="lbl">Peso total (kg)</div></div>
      <div class="card"><div class="num">${data.total_barras}</div><div class="lbl">Barras</div></div>
      <div class="card"><div class="num">${data.n_tipos}</div><div class="lbl">Tipos</div></div>
      <div class="card"><div class="num">${data.validacion.puntuacion}</div><div class="lbl">Puntuación /100</div></div>
      <div class="card"><div class="num">${data.validacion.errores.length}</div><div class="lbl">Errores</div></div>
    </div>
    <p style="font-size:12px;color:#64748b;margin-top:10px">${data.obra} · ${data.normativa}</p>
  `;

  // Barras table
  let html = `<table><tr><th>Marca</th><th>Ø</th><th>Forma</th><th>Dimensiones</th><th>L.des (mm)</th><th>Cant</th><th>Peso (kg)</th><th>Ubicación</th></tr>`;
  data.barras.forEach(b => {
    const dims = (b.dimensiones || []).map(d => Math.round(d)).join(" + ");
    html += `<tr><td><strong>${b.marca}</strong></td><td>${b.diametro}</td>
      <td>${b.forma.nombre}</td><td>${dims}</td><td>${b.desarrollo_mm}</td>
      <td>${b.cantidad}</td><td>${b.peso_kg}</td><td style="font-size:11px">${b.ubicacion||"-"}</td></tr>`;
  });
  html += `</table>`;
  document.getElementById("res-barras").innerHTML = html;

  // Plano
  loadPlano(data);

  // Validacion
  let vhtml = "";
  if (data.validacion.errores.length) {
    vhtml += `<h3 style="color:#dc2626;margin-bottom:8px">Errores (${data.validacion.errores.length})</h3>`;
    data.validacion.errores.forEach(e => {
      vhtml += `<div class="error-item ERROR"><span class="error-tag">${e.codigo}</span>
        <div><div>${e.mensaje}</div>${e.sugerencia ? `<small style="color:#64748b">${e.sugerencia}</small>` : ""}</div></div>`;
    });
  }
  if (data.validacion.advertencias.length) {
    vhtml += `<h3 style="color:#d97706;margin:12px 0 8px">Advertencias (${data.validacion.advertencias.length})</h3>`;
    data.validacion.advertencias.forEach(a => {
      vhtml += `<div class="error-item ADVERTENCIA"><span class="error-tag">${a.codigo}</span>
        <div><div>${a.mensaje}</div>${a.sugerencia ? `<small style="color:#64748b">${a.sugerencia}</small>` : ""}</div></div>`;
    });
  }
  if (!vhtml) vhtml = '<p style="color:#16a34a;font-weight:500">✓ Sin incidencias</p>';
  document.getElementById("res-validacion").innerHTML = vhtml;

  // Export
  document.getElementById("res-exportar").innerHTML = `
    <h3 style="margin-bottom:12px">Exportar resultados</h3>
    <div class="export-btns">
      <button class="btn btn-primary" onclick='exportarDatos(${JSON.stringify(data).replace(/'/g,"\\'")})'>📋 Copiar JSON</button>
      <button class="btn btn-primary" onclick="generarPlanoSVG()">📐 Descargar SVG</button>
      <button class="btn btn-primary" onclick="generarInforme()">📄 Generar Informe</button>
    </div>
    <div id="export-msg" style="margin-top:10px;font-size:12px;color:#64748b"></div>
  `;

  window._ultimosDatos = data;
}

function loadPlano(data) {
  const div = document.getElementById("res-plano");
  div.innerHTML = '<p style="color:#64748b">Cargando plano...</p>';

  fetch(API + "/api/plano", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ obra: data.obra, normativa: data.normativa, barras: data.barras.map(b => ({
      marca: b.marca, codigo_forma: b.forma.codigo, dimensiones: b.dimensiones || [b.desarrollo_mm],
      diametro: b.diametro, acero: b.acero, cantidad: b.cantidad, recubrimiento: b.recubrimiento||20,
      ubicacion: b.ubicacion,
    }))}),
  })
  .then(r => r.json())
  .then(d => {
    div.innerHTML = `<div class="plano-container">${d.svg}</div>`;
  })
  .catch(() => {
    div.innerHTML = '<p style="color:#dc2626">Error al generar plano</p>';
  });
}

// ─── Exports ───
function exportarDatos(data) {
  const json = JSON.stringify(data, null, 2);
  navigator.clipboard.writeText(json).then(() => {
    document.getElementById("export-msg").textContent = "✓ Copiado al portapapeles";
  }).catch(() => {
    const blob = new Blob([json], {type: "application/json"});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "despiece.json";
    a.click();
  });
}

function generarPlanoSVG() {
  const svg = document.querySelector(".plano-container svg");
  if (!svg) { document.getElementById("export-msg").textContent = "Genera primero el plano"; return; }
  const blob = new Blob([svg.outerHTML], {type: "image/svg+xml"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "plano_taller.svg";
  a.click();
  document.getElementById("export-msg").textContent = "✓ SVG descargado";
}

async function generarInforme() {
  const data = window._ultimosDatos;
  if (!data) return;
  const res = await fetch(API + "/api/plano", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ obra: data.obra, normativa: data.normativa, barras: data.barras.map(b => ({
      marca: b.marca, codigo_forma: b.forma.codigo, dimensiones: b.dimensiones || [b.desarrollo_mm],
      diametro: b.diametro, acero: b.acero, cantidad: b.cantidad, recubrimiento: b.recubrimiento||20,
      ubicacion: b.ubicacion,
    }))}),
  });
  const d = await res.json();
  const html = generarHTMLInforme(data, d.svg);
  const blob = new Blob([html], {type: "text/html"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "informe.html";
  a.click();
  document.getElementById("export-msg").textContent = "✓ Informe HTML descargado";
}

function generarHTMLInforme(data, svg) {
  let html = `<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Informe - ${data.obra}</title>
  <style>
    body { font-family: Helvetica, Arial, sans-serif; padding: 30px; font-size: 12px; }
    h1 { color: #1e293b; border-bottom: 2px solid #3b82f6; padding-bottom: 6px; }
    h2 { color: #475569; margin-top: 20px; }
    table { width: 100%; border-collapse: collapse; margin: 10px 0; }
    th { background: #1e293b; color: white; padding: 6px 8px; text-align: center; }
    td { padding: 4px 8px; border: 1px solid #e2e8f0; text-align: center; }
    tr:nth-child(even) { background: #f8fafc; }
    .error { background: #fef2f2; border-left: 3px solid #dc2626; padding: 8px; margin: 4px 0; }
    .warn { background: #fffbeb; border-left: 3px solid #d97706; padding: 8px; margin: 4px 0; }
    .cards { display: flex; gap: 12px; }
    .card { background: #f1f5f9; border-radius: 6px; padding: 10px 15px; text-align: center; flex: 1; }
    .card .n { font-size: 20px; font-weight: bold; color: #1e293b; }
    .card .l { font-size: 10px; color: #64748b; }
    .plano { width: 100%; overflow: auto; margin: 15px 0; }
    .plano svg { max-width: 100%; }
  </style></head><body>
  <h1>Despiece: ${data.obra}</h1>
  <p>Normativa: ${data.normativa} · Fecha: ${new Date().toLocaleDateString()}</p>
  <div class="cards">
    <div class="card"><div class="n">${data.total_kg}</div><div class="l">kg totales</div></div>
    <div class="card"><div class="n">${data.total_barras}</div><div class="l">barras</div></div>
    <div class="card"><div class="n">${data.validacion.puntuacion}</div><div class="l">puntuación</div></div>
  </div>
  <h2>Barras</h2><table><tr><th>Marca</th><th>Ø</th><th>Forma</th><th>Dimensiones</th><th>L.des</th><th>Cant</th><th>Peso</th></tr>`;
  data.barras.forEach(b => {
    html += `<tr><td>${b.marca}</td><td>${b.diametro}</td><td>${b.forma.nombre}</td>
      <td>${(b.dimensiones||[]).map(d=>Math.round(d)).join("+")}</td>
      <td>${b.desarrollo_mm}</td><td>${b.cantidad}</td><td>${b.peso_kg}</td></tr>`;
  });
  html += `</table>`;
  if (svg) html += `<h2>Plano</h2><div class="plano">${svg}</div>`;
  if (data.validacion.errores.length || data.validacion.advertencias.length) {
    html += `<h2>Validación</h2>`;
    data.validacion.errores.forEach(e => html += `<div class="error"><strong>${e.codigo}:</strong> ${e.mensaje}</div>`);
    data.validacion.advertencias.forEach(a => html += `<div class="warn"><strong>${a.codigo}:</strong> ${a.mensaje}</div>`);
  }
  html += `</body></html>`;
  return html;
}

// ─── Formas ───
(async () => {
  try {
    const res = await fetch(API + "/api/formas");
    const data = await res.json();
    const grid = document.getElementById("formas-grid");
    grid.innerHTML = data.formas.map(f => `
      <div class="forma-card">
        <div class="codigo">${f.codigo}</div>
        <div class="nombre">${f.nombre}</div>
        <div class="meta">${f.n_segmentos} seg · ${f.angulos.length ? f.angulos.map(a => a+"°").join(", ") : "sin ángulos"} · ${f.es_cerrado ? "Cerrado" : "Abierto"}</div>
      </div>
    `).join("");
  } catch (e) {}
})();

// ─── Status ───
function setStatus(msg, error) {
  const el = document.getElementById("status");
  el.textContent = msg;
  el.style.color = error ? "#ef4444" : "#94a3b8";
}
