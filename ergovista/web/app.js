const $ = (id) => document.getElementById(id);
const mandar = (orden, cuerpo) =>
  fetch("/api/" + orden, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
const accion = (valor) => mandar("accion", { valor });
const reloj = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const POSTURA = { encorvada: "Espalda encorvada", inclinada: "Cabeza inclinada" };
let belleza = [], mirandoAntes = false, raton = null, cola = Promise.resolve();
let estado, ultimo = null, ultimoClic = null, quitar;

function hablar(texto) {
  if (!window.speechSynthesis) return;
  const v = new SpeechSynthesisUtterance(texto);
  v.lang = "es-ES";
  const voz = speechSynthesis.getVoices().find((x) => x.lang.startsWith("es"));
  if (voz) v.voice = voz;
  speechSynthesis.cancel();
  speechSynthesis.speak(v);
}

function pintarCalc(c) {
  $("calc").hidden = !c.abierta;
  $("calcOpciones").hidden = !c.abierta;
  $("signo").hidden = !c.gesto;
  if (c.gesto) {
    $("signo").lastChild.textContent = c.gesto.tecla === "cerrar" ? "✕" : c.gesto.tecla;
    $("signo").classList.toggle("hecho", c.gesto.hecho);
    $("anillo").style.strokeDashoffset = c.gesto.hecho ? 0 : 276.5 * (1 - c.gesto.progreso);
  }
  if (!c.abierta) return;
  const [x, y, an, al] = c.zona, pc = (n) => n * 100 + "%";
  $("teclado").hidden = c.gestos;
  $("bModoCalc").textContent = c.gestos ? "Usar el teclado en el aire" : "Usar signos con las manos";
  $("guiaCalc").hidden = !c.gestos;
  $("guiaTexto").textContent = c.gestos
    ? "Mantén cada signo 1 segundo, hasta que se cierre el círculo. Para repetir el mismo número, baja la mano y hazlo otra vez."
    : "Apunta con el índice y junta el pulgar para pulsar.";
  for (const d of $("guiaCalc").children) d.classList.toggle("ahora", c.gesto?.tecla === d.dataset.t);
  Object.assign($("teclado").style, { left: pc(x), top: pc(y), width: pc(an), height: pc(al) });
  const p = document.querySelector(".pantalla");
  Object.assign(p.style, { left: pc(x), top: pc(y + al + 0.015), width: pc(an) });
  $("calcAntes").textContent = c.error || c.anterior;
  $("calcTexto").textContent = c.texto || "0";
  $("calcTexto").classList.toggle("largo", c.texto.length > 17);
  for (const b of $("teclado").children) b.classList.toggle("encima", b.textContent === c.encima);
  $("cursor").hidden = !c.cursor;
  if (c.cursor) {
    $("cursor").style.left = pc(c.cursor[0]);
    $("cursor").style.top = pc(c.cursor[1]);
    $("cursor").classList.toggle("cerrada", c.cerrada);
  }
  if (c.clic && c.clic.n !== ultimoClic) {
    ultimoClic = c.clic.n;
    const b = [...$("teclado").children].find((t) => t.textContent === c.clic.tecla);
    b?.classList.add("clic");
    setTimeout(() => b?.classList.remove("clic"), 160);
  }
}

// ---------- alarma y avisos de Windows ----------
let audio, pitidos = null;
function pitar() {
  audio ??= new AudioContext();
  audio.resume();
  const o = audio.createOscillator(), v = audio.createGain(), t = audio.currentTime;
  o.type = "square";
  o.frequency.setValueAtTime(880, t);
  o.frequency.setValueAtTime(1320, t + 0.15);
  v.gain.setValueAtTime(0.5, t);
  v.gain.exponentialRampToValueAtTime(0.001, t + 0.35);
  o.connect(v).connect(audio.destination);
  o.start(t);
  o.stop(t + 0.36);
}
function alarma(si) {
  $("peligro").hidden = !si;
  if (si && !pitidos) { pitar(); pitidos = setInterval(pitar, 420); }
  if (!si && pitidos) { clearInterval(pitidos); pitidos = null; }
}
function sistema(texto) {
  if (window.Notification?.permission === "granted")
    new Notification("ErgoVista", { body: texto, requireInteraction: true, tag: texto, renotify: true });
}

function mostrar(texto, tipo) {
  $("aviso").textContent = texto;
  $("aviso").className = `aviso ver ${tipo}`;
  clearTimeout(quitar);
  quitar = setTimeout(() => $("aviso").classList.remove("ver"), 5000);
}

function avisos(lista) {
  const fin = lista.at(-1)?.id ?? 0;
  if (ultimo === null) ultimo = fin;   // al recargar no repite los viejos
  if (fin < ultimo) ultimo = 0;        // Python se ha reiniciado
  for (const a of lista) {
    if (a.id <= ultimo) continue;
    ultimo = a.id;
    mostrar(a.texto, a.tipo);
    if (a.voz) hablar(a.texto);
    if (a.sistema) sistema(a.texto);
    if (a.sistema && !estado.alarma) pitar();
  }
}

function pintarIdentidad(e) {
  const f = e.ficha, m = e.medidas;
  $("mId").hidden = !f && !e.analisis;
  if ($("mId").hidden) return;
  const conocida = f && f.nombre !== "Desconocido";
  $("idNombre").textContent = f ? f.nombre : e.personas.length ? "No te veo" : "Sin registrar";
  $("idEstado").textContent = !e.personas.length ? "Pulsa Personas para registrar una cara." : !f ? "" : !conocida ? "Esta persona no está registrada."
    : `Parecido ${f.parecido} %. ` + (f.verificada ? "Verificada: ha parpadeado." : "Parpadea para confirmar que no eres una foto.");
  const filas = [];
  if (conocida) filas.push(["Ocupación", f.ocupacion, 1], ["Nota", f.nota, 1], ["Registrada el", f.alta, 1]);
  if (m) filas.push(["Giro", m.giro + "°"], ["Arriba o abajo", m.altura + "°"], ["Inclinación", m.inclinacion + "°"],
    ["Ojos abiertos", m.ojos + " %"], ["Boca abierta", m.boca + " %"], ["Sonrisa", m.sonrisa + " %"]);
  $("idDatos").replaceChildren(...filas.filter((x) => x[1]).map(([t, v, ancho]) => {
    const d = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = t; dd.textContent = v;
    if (ancho) d.className = "ancho";
    d.append(dt, dd);
    return d;
  }));
}

function capa(e) {
  let t = "", s = "", p = null;
  if (e.error) [t, s] = ["No hay cámara", e.error];
  else if (e.registrando) [t, s, p] = [`Registrando a ${e.registrando.nombre}`, "Una sola persona delante. Mueve un poco la cabeza.", e.registrando.progreso];
  else if ((e.calc.abierta || e.pizarra.abierta || e.analisis || e.filtro !== "nada") && e.fase !== "calibrando") t = "";
  else if (e.fase === "espera") [t, s] = ["Cuida tu vista y tu espalda", `Siéntate recta, a unos ${e.config.distancia_cm} cm de la pantalla, y pulsa Empezar.`];
  else if (e.fase === "pausa") [t, s] = ["En pausa", "Ahora no se mide nada."];
  else if (e.fase === "calibrando") [t, s, p] = e.cara
    ? ["Quédate recta y mira la pantalla", "Estoy aprendiendo tu postura buena", e.calibrado]
    : ["No te veo la cara", "Ponte delante de la cámara y con luz", e.calibrado];
  $("capa").hidden = !t;
  const [a, b, c] = $("capa").children;
  a.textContent = t; b.textContent = s; c.hidden = p === null; c.value = p ?? 0;
}

const barra = (b, t, v, max) => {
  $(t).textContent = reloj(v);
  $(b).style.width = Math.min(100, (100 * v) / max) + "%";
  $(b).classList.toggle("mal", v >= max);
};

function pintar(e) {
  estado = e;
  const mide = e.fase === "midiendo", mal = (id, t) => $(id).classList.toggle("mal", e.activas.includes(t));
  $("bPrincipal").textContent = mide ? "Pausar" : e.fase === "pausa" ? "Continuar" : "Empezar";
  $("bPrincipal").disabled = e.fase === "calibrando";
  $("bCalibrar").disabled = !mide && e.fase !== "pausa";
  $("bTerminar").disabled = e.fase === "espera";
  $("camara").classList.toggle("mal", e.activas.length > 0);

  $("dist").textContent = e.distancia ?? "–";
  $("aguja").hidden = e.distancia === null;
  $("aguja").style.left = Math.min(100, Math.max(0, ((e.distancia - 20) / 80) * 100)) + "%";
  mal("mDist", "Muy cerca");
  $("post").textContent = !mide ? "–" : !e.cara ? "No te veo" : POSTURA[e.postura] || "Bien";
  mal("mPost", "Mala postura");
  $("parp").textContent = e.parpadeos ?? "–";
  $("parpNota").textContent = !mide ? "" : e.parpadeos === null ? `Contados: ${e.parpadeos_total}. Falta un minuto de datos.` : `Contados: ${e.parpadeos_total}. Mínimo: ${e.parpadeos_min}.`;
  mal("mParp", "Pocos parpadeos");
  $("luz").textContent = e.luz === null ? "–" : e.luz < e.luz_min ? "Poca" : "Bien";
  mal("mLuz", "Poca luz");
  barra("bVista", "tVista", e.vista, e.vista_max);
  barra("bSent", "tSent", e.sentada, e.sentada_max);

  $("hNota").textContent = e.hoy.nota ?? "–";
  $("hMin").textContent = `${e.hoy.minutos} min`;
  $("hAgua").textContent = e.hoy.agua;
  $("registro").innerHTML = e.registro.map((r) => `<li class="${r.clase}"><time>${r.hora}</time><span>${r.tipo}</span></li>`).join("");
  $("cara").textContent = e.cara_gesto ?? "–";
  $("sueno").textContent = { despierta: "Despierta", cansada: "Pareces cansada", dormida: "¡Alarma!" }[e.sueno] ?? "";
  $("mCara").classList.toggle("mal", e.sueno === "cansada" || e.sueno === "dormida");
  $("mano").textContent = e.en_mano.join(", ") || "Nada";
  const vistos = [...new Set(e.objetos.map((o) => o.nombre))].filter((n) => !e.en_mano.includes(n));
  $("vista").textContent = vistos.length ? "A la vista: " + vistos.join(", ") : "";
  pintarIdentidad(e);
  for (const b of document.querySelectorAll("[data-f]")) b.classList.toggle("activo", b.dataset.f === e.filtro), (b.disabled = e.config.conductor);
  $("cajaFuerza").hidden = !belleza.includes(e.filtro);
  if (document.activeElement !== $("fuerza") && !mirandoAntes) $("fuerza").value = e.fuerza;
  $("bAnalisis").textContent = e.analisis ? "Quitar análisis" : "Analizar cara";
  $("bPizarra").textContent = e.pizarra.abierta ? "Cerrar pizarra" : "Pizarra";
  $("bPizarra").disabled = e.config.conductor;
  const z = e.pizarra;
  $("pizBotones").hidden = !z.abierta && !z.hay;
  $("camara").classList.toggle("dibuja", z.abierta);
  for (const b of document.querySelectorAll("[data-modo]")) b.classList.toggle("activo", b.dataset.modo === z.modo);
  for (const b of document.querySelectorAll("[data-grosor]")) b.classList.toggle("activo", b.dataset.grosor === z.grosor);
  $("bLapiz").hidden = z.modo !== "objeto";
  $("bLapiz").textContent = "Mantén para pintar (o tecla espacio)";
  $("bLapiz").classList.toggle("activo", z.lapiz);
  $("estadoLapiz").hidden = !z.abierta;
  $("estadoLapiz").classList.toggle("si", z.pinta || !!raton);
  $("estadoLapiz").textContent = z.pinta || raton ? "Pintando" : z.modo === "objeto" && !z.objeto ? "No veo el objeto" : "Parado";
  $("guiaPizarra").textContent = (z.modo === "mano"
    ? "☝️ Un dedo: pinta. ✌️ Dos dedos o mano abierta: para y te mueves sin pintar."
    : z.objeto ? `Lápiz: ${z.objeto}. Mantén la tecla espacio para pintar y suéltala para parar.`
    : "Coge un objeto (manzana, móvil, taza…) y muévelo delante de la cámara.") + " También puedes dibujar con el ratón sobre la imagen.";
  for (const b of document.querySelectorAll("[data-color]")) b.classList.toggle("activo", b.dataset.color === e.pizarra.color);
  document.body.classList.toggle("modo", e.config.conductor);
  $("bCalc").disabled = e.config.conductor;
  $("bCalc").textContent = e.calc.abierta ? "Cerrar calculadora" : "Calculadora";
  $("ayuda").hidden = !e.ayuda;
  $("ayuda").lastChild.value = e.ayuda;
  const objetos = e.filtro !== "nada" ? [] : e.objetos.map((o) => {
    const n = document.createElement("span");
    n.className = o.mano ? "objeto mano" : "objeto";
    n.textContent = o.conf ? `${o.nombre} ${o.conf} %` : o.nombre;
    n.style.left = o.x * 100 + "%";
    n.style.top = o.y * 100 + "%";
    return n;
  });
  if (e.pizarra.cursor) {
    const c = document.createElement("i");
    c.className = e.pizarra.pinta ? "cursor cerrada" : "cursor";
    c.style.left = e.pizarra.cursor[0] * 100 + "%";
    c.style.top = e.pizarra.cursor[1] * 100 + "%";
    objetos.push(c);
  }
  $("nombres").replaceChildren(...objetos, ...(e.filtro === "nada" ? e.vistas : []).map((v) => {
    const n = document.createElement("span");
    n.className = v.nombre === "Desconocido" ? "nombre no" : "nombre";
    n.textContent = v.nombre;  // texto, nunca HTML: el nombre lo escribe una persona
    n.style.left = v.x * 100 + "%";
    n.style.top = Math.max(0.1, v.y) * 100 + "%";
    return n;
  }));
  pintarCalc(e.calc);
  alarma(e.alarma);
  capa(e);
  avisos(e.avisos);
}

$("bPrincipal").onclick = () => {
  audio ??= new AudioContext();  // el navegador solo deja sonar después de un clic
  audio.resume();
  if (window.Notification?.permission === "default") Notification.requestPermission();
  accion(estado.fase === "midiendo" ? "pausar" : "empezar");
};
$("bCalibrar").onclick = () => accion("calibrar");
$("bTerminar").onclick = async () => {
  const r = await accion("terminar");
  r.ok ? mostrar("Guardado. Ya puedes actualizar Power BI.", "bien") : mostrar((await r.json()).error, "alerta");
};
$("bAjustes").onclick = () => { $("cDist").value = estado.config.distancia_cm; $("cVoz").checked = estado.config.voz; $("cCond").checked = estado.config.conductor; $("dlg").showModal(); };
$("bGuardar").onclick = () => { mandar("config", { distancia_cm: Number($("cDist").value) || 60, voz: $("cVoz").checked, conductor: $("cCond").checked }); $("dlg").close(); };
fetch("/api/filtros").then((r) => r.json()).then((f) => {
  belleza = f.belleza;
  for (const [k, t] of Object.entries(f.nombres)) {
    const b = document.createElement("button");
    b.dataset.f = k;
    b.textContent = t;
    $(k === "nada" || belleza.includes(k) ? "fBelleza" : "fOtros").append(b);
  }
});
$("filtros").onclick = (ev) => ev.target.dataset.f && mandar("filtro", { valor: ev.target.dataset.f });
$("fuerza").oninput = () => mandar("fuerza", { valor: Number($("fuerza").value) });
$("fuerza").onchange = () => $("fuerza").blur();
const antes = (si) => {
  if (si === mirandoAntes) return;
  mirandoAntes = si;
  mandar("fuerza", { valor: si ? 0 : Number($("fuerza").value) });
};
$("bAntes").onpointerdown = () => antes(true);
window.addEventListener("pointerup", () => antes(false));
window.addEventListener("pointercancel", () => antes(false));
window.addEventListener("blur", () => antes(false));
$("bFoto").onclick = () => { const a = document.createElement("a"); a.href = "/foto.jpg"; a.download = ""; a.click(); };
$("bAnalisis").onclick = () => accion("analisis");
$("bPizarra").onclick = () => accion("pizarra");
// El lápiz pinta solo mientras se mantiene el botón o la tecla espacio.
let apretado = false;
const apretar = (si) => {
  if (si === apretado) return;
  apretado = si;
  cola = cola.then(() => accion(si ? "pintar_si" : "pintar_no")).catch(() => {});
};
$("bLapiz").onpointerdown = (ev) => { ev.preventDefault(); apretar(true); };
for (const e of ["pointerup", "pointercancel", "blur"]) window.addEventListener(e, () => apretar(false));
document.addEventListener("visibilitychange", () => document.hidden && apretar(false));
document.querySelectorAll("[data-modo]").forEach((b) => (b.onclick = () => { accion("pizarra_" + b.dataset.modo); b.blur(); }));
document.querySelectorAll("[data-grosor]").forEach((b) => (b.onclick = () => { mandar("grosor", { valor: b.dataset.grosor }); b.blur(); }));
const escribe = () => document.querySelector("dialog[open]") || /^(INPUT|SELECT)$/.test(document.activeElement?.tagName);
window.addEventListener("keydown", (ev) => {
  if (!estado?.pizarra.abierta || escribe()) return;
  if (ev.code === "KeyZ" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); accion("deshacer"); }
  if (ev.code !== "Space" || estado.pizarra.modo !== "objeto") return;
  ev.preventDefault();
  if (!ev.repeat) apretar(true);
});
window.addEventListener("keyup", (ev) => {
  if (ev.code !== "Space" || !apretado) return;
  ev.preventDefault();
  apretar(false);
});
// Dibujar con el ratón: los puntos se mandan juntos y en orden.
const enviarTrazo = () => {
  if (!raton?.puntos.length) return;
  const { puntos, nuevo } = raton;
  raton.puntos = [];
  raton.nuevo = false;
  cola = cola.then(() => mandar("trazo", { puntos, nuevo })).catch(() => {});
};
const puntoRaton = (ev) => {
  const r = $("video").getBoundingClientRect();
  raton.puntos.push([(ev.clientX - r.left) / r.width, (ev.clientY - r.top) / r.height]);
};
$("camara").onpointerdown = (ev) => {
  if (!estado?.pizarra.abierta || ev.button) return;
  ev.preventDefault();
  $("camara").setPointerCapture(ev.pointerId);
  raton = { puntos: [], nuevo: true };
  puntoRaton(ev);
};
$("camara").onpointermove = (ev) => raton && (ev.getCoalescedEvents?.() ?? [ev]).forEach(puntoRaton);
const soltar = () => { enviarTrazo(); raton = null; };
$("camara").onpointerup = soltar;
$("camara").onpointercancel = soltar;
setInterval(enviarTrazo, 60);
$("bDeshacer").onclick = () => accion("deshacer");
$("bLimpiar").onclick = () => accion("borrar_pizarra");
document.querySelectorAll("[data-color]").forEach((b) => (b.onclick = () => mandar("color", { valor: b.dataset.color })));
$("bCalc").onclick = () => accion("calculadora");
function listar() {
  $("lista").replaceChildren(...estado.personas.map((n) => {
    const li = document.createElement("li"), t = document.createElement("span"), b = document.createElement("button");
    t.textContent = n;
    b.textContent = "Borrar";
    b.onclick = async () => { await mandar("borrar_persona", { valor: n }); li.remove(); };
    li.append(t, b);
    return li;
  }));
}
$("bPersonas").onclick = () => { listar(); $("fPersona").reset(); $("dlgP").showModal(); };
$("pCerrar").onclick = () => $("dlgP").close();
$("fPersona").onsubmit = (ev) => {
  ev.preventDefault();
  mandar("registrar", { nombre: $("pNombre").value, ocupacion: $("pOcup").value, nota: $("pNota").value, permiso: $("pPermiso").checked });
  $("dlgP").close();
};
const SIGNOS = [["+", "Índice y pulgar en L"], ["−", "Mano plana tumbada"], ["×", "Mano en forma de C"], ["÷", "Mano plana en diagonal"],
  ["=", "👍 Pulgar arriba"], ["⌫", "👎 Pulgar abajo"], [",", "👌 OK"], ["0", "✊ Puño"],
  ["1", "☝️ a 5 ✋: cuenta dedos"], ["6", "a 9: suma las dos manos"], ["cerrar", "Los diez dedos: cerrar"]];
$("guiaCalc").innerHTML = SIGNOS.map(([t, x]) => `<div data-t="${t}"><b>${t === "cerrar" ? "✕" : t}</b>${x}</div>`).join("");
$("bModoCalc").onclick = () => accion("modo_calc");
const TECLAS = ["C", "(", ")", "÷", "7", "8", "9", "×", "4", "5", "6", "−", "1", "2", "3", "+", "0", ",", "⌫", "="];
$("teclado").innerHTML = TECLAS.map((t) => `<button class="${t === "=" ? "igual" : "÷×−+C()⌫".includes(t) ? "op" : ""}">${t}</button>`).join("");
$("teclado").onclick = (ev) => ev.target.tagName === "BUTTON" && mandar("tecla", { valor: ev.target.textContent });
$("video").src = "/video";
const canal = new EventSource("/api/eventos");
canal.onmessage = (m) => pintar(JSON.parse(m.data));
canal.onerror = () => { alarma(false); capa({ error: "ErgoVista se ha cerrado. Ábrelo otra vez y recarga esta página." }); };
