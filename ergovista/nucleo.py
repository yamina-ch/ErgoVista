"""El cerebro: recibe lo que ve la cámara, decide los avisos y guarda cada minuto."""
import json
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

from . import gestos as g
from . import salud as s
from .calculadora import TECLAS, Calculadora
from .fatiga import Fatiga, gesto_de_cara
from .personas import CAMPOS, DESCONOCIDO, MUESTRAS

COLORES = {"ambar": (84, 180, 255), "agua": (194, 214, 79), "rojo": (89, 111, 255), "blanco": (250, 250, 250),
           "rosa": (190, 90, 245), "violeta": (235, 110, 150), "verde": (90, 200, 90), "negro": (25, 20, 18)}
GROSORES = {"fino": 4, "medio": 8, "grueso": 16}
MAX_PUNTOS = 8000

CONFIG = {"distancia_cm": 60, "voz": True, "conductor": False}
TEXTOS = {
    "Muy cerca": "Estás muy cerca. Aléjate un poco de la pantalla.",
    "Mala postura": "Cuida la espalda. Siéntate recta.",
    "Poca luz": "Hay poca luz. Enciende una lámpara.",
    "Pocos parpadeos": "Parpadeas poco. Cierra los ojos unos segundos.",
    "Descansa la vista": "Mira algo lejos durante veinte segundos.",
    "Levántate": "Llevas mucho tiempo sentada. Levántate un momento.",
    "Móvil al conducir": "Deja el móvil. Mira la carretera.",
    "No miras al frente": "Mira al frente.",
}
# En modo conductor solo suenan los avisos de seguridad.
SOLO_CONDUCTOR = {"Móvil al conducir", "No miras al frente"}
AYUDA_S = 2.0  # segundos con la mano abierta para pedir ayuda


@dataclass
class Mano:
    puntos: object
    indice: tuple = (0.0, 0.0)


@dataclass
class CaraVista:
    x: float
    y: float
    huella: object = None  # 128 números, o None si en este fotograma no se calcula


@dataclass
class ObjetoVisto:
    nombre: str
    caja: tuple  # x1, y1, x2, y2 entre 0 y 1
    en_mano: bool = False
    confianza: float = 0.0


@dataclass
class Percepcion:
    """Lo que la cámara ve en un fotograma."""
    cara: object = None
    luz: float = 50.0
    bebida_en_boca: bool = False
    manos: list = field(default_factory=list)
    en_mano: list = field(default_factory=list)
    caras: list = field(default_factory=list)  # la más grande primero
    objetos: list = field(default_factory=list)
    pincel: tuple = None  # x, y, nombre del objeto con el que se dibuja


def validar(datos, actual):
    nueva = dict(actual)
    if "distancia_cm" in datos:
        nueva["distancia_cm"] = min(max(int(datos["distancia_cm"]), 40), 120)
    for k in ("voz", "conductor"):
        if isinstance(datos.get(k), bool):
            nueva[k] = datos[k]
    return nueva


class Nucleo:
    ENTRE_VOCES = 12.0

    def __init__(self, datos, personas, ruta_config=None, reloj=datetime.now, filtros=("nada",)):
        self.datos, self.personas, self.ruta_config, self.reloj = datos, personas, ruta_config, reloj
        self.config = dict(CONFIG)
        if ruta_config and ruta_config.exists():
            try:
                self.config = validar(json.loads(ruta_config.read_text("utf-8")), CONFIG)
            except (ValueError, TypeError, AttributeError):
                print("Aviso: config.json no es válido. Se usan los ajustes normales.")
        self.fase = "espera"  # espera, calibrando, midiendo, pausa
        self.calibrador = self.ref = None
        self.avisos, self._id, self.registro = deque(maxlen=12), 0, deque(maxlen=6)
        self.hoy = datos.hoy()
        self.calc, self.calc_abierta = Calculadora(), False
        self.puntero, self.tecla_encima, self.ultimo_clic = g.Puntero(), None, None
        self.gesto_calc, self.gesto_ayuda = g.Confirmador(0.9), g.Confirmador(AYUDA_S)
        self.calc_gestos, self.gesto_tecla = False, g.Confirmador(1.0)
        self.en_mano, self._objetos, self.objetos = [], {}, []
        self.filtros, self.filtro, self.gesto_filtro = list(filtros), "nada", g.Confirmador(0.9)
        self.fuerza = 1.0
        self.pizarra, self.trazos, self.color, self._trazo = False, [], "ambar", None
        self.modo_pizarra, self.lapiz, self.grosor = "mano", False, "medio"
        self.dedo, self._sin_mano, self._duda, self._reloj, self._marcas = None, 0.0, 0.0, 0.0, []
        self.pincel, self._raton = None, None
        self.analisis = False
        self.vida, self.vivo = s.Parpadeo(), False
        self.vistas, self.registro_persona = [], None
        self._reiniciar()

    def _reiniciar(self):
        self.sesion = self.reloj().strftime("%Y%m%d-%H%M%S")
        self.cara, self.distancia, self.postura, self.luz = None, None, None, None
        self.parpadeo, self.trago = s.Parpadeo(), s.Trago()
        self.alarmas = {
            "Muy cerca": s.Alarma(8, 60), "Mala postura": s.Alarma(15, 60),
            "Poca luz": s.Alarma(30, 600), "Pocos parpadeos": s.Alarma(10, 180),
            "Descansa la vista": s.Alarma(s.VISTA_CADA, 300), "Levántate": s.Alarma(s.SENTADA_MAX, 600),
            "Móvil al conducir": s.Alarma(1.5, 15), "No miras al frente": s.Alarma(2.5, 10),
        }
        self.fatiga = Fatiga()
        self.vista = self.sentada = self.fuera = self.lejos = 0.0
        self.descanso_contado, self.silencio = True, 0.0
        self._nuevo_minuto()

    # ---------- avisos y eventos ----------
    def avisar(self, texto, tipo="info", voz=True, sistema=False):
        self._id += 1
        self.avisos.append({"id": self._id, "texto": texto, "tipo": tipo,
                            "voz": voz and self.config["voz"], "sistema": sistema})

    def _evento(self, tipo, clase):
        ahora = self.reloj()
        self.datos.eventos({"momento": ahora.isoformat(" ", "seconds"), "sesion": self.sesion,
                            "tipo": tipo, "clase": clase})
        self.registro.appendleft({"hora": ahora.strftime("%H:%M"), "tipo": tipo, "clase": clase})

    def _bueno(self, tipo, texto):
        self._evento(tipo, "Bueno")
        self.avisar(texto, "bien", voz=False)

    # ---------- órdenes ----------
    def accion(self, nombre):
        if nombre == "empezar" and self.fase in ("espera", "pausa"):
            if self.fase == "pausa":
                self.fase = "midiendo"
                self._nuevo_minuto()
            else:
                self._calibrar()
        elif nombre == "calibrar":
            self._guardar_minuto()
            self._calibrar()
        elif nombre == "pausar" and self.fase == "midiendo":
            self._guardar_minuto()
            self.fase = "pausa"
        elif nombre == "terminar":
            self._guardar_minuto()
            self.fase = "espera"
            self.datos.exportar()

        elif nombre == "calculadora":
            self.calc_abierta = not self.calc_abierta and not self.config["conductor"]
            self.pizarra = False
            self.puntero.reiniciar()
            self.tecla_encima = None
        elif nombre == "modo_calc":
            self.calc_gestos = not self.calc_gestos
            self.puntero.reiniciar()
            self.gesto_tecla.reiniciar()
        elif nombre == "pizarra":
            self.pizarra = not self.pizarra and not self.config["conductor"]
            self.calc_abierta = False
            self.puntero.reiniciar()
            self._terminar_trazo()
            self.pincel, self.dedo, self._raton, self.lapiz = None, None, None, False
        elif nombre in ("pizarra_mano", "pizarra_objeto"):
            self.modo_pizarra = nombre[8:]
            self.puntero.reiniciar()
            self._terminar_trazo()
            self.pincel, self.dedo, self.lapiz = None, None, False
        elif nombre in ("pintar_si", "pintar_no"):
            self.lapiz = nombre == "pintar_si" and self.pizarra
            if not self.lapiz:
                self._terminar_trazo()
        elif nombre == "borrar_pizarra":
            self.trazos, self._trazo, self._raton = [], None, None
        elif nombre == "deshacer":
            self.trazos, self._trazo, self._raton = self.trazos[:-1], None, None
        elif nombre == "analisis":
            self.analisis = not self.analisis
        elif nombre == "ayuda":
            self._evento("Ayuda", "Aviso")
            self.avisar("Has pedido ayuda", "peligro", sistema=True)

    def pulsar(self, tecla):
        self.calc.pulsar(tecla)
        self.ultimo_clic = {"tecla": tecla, "n": (self.ultimo_clic or {"n": 0})["n"] + 1}

    # ---------- personas ----------
    def elegir_filtro(self, nombre):
        if nombre in self.filtros and not self.config["conductor"]:
            self.filtro = nombre

    def elegir_fuerza(self, valor):
        self.fuerza = min(max(float(valor), 0), 100) / 100

    def elegir_color(self, nombre):
        if nombre in COLORES:
            self.color = nombre

    def elegir_grosor(self, nombre):
        if nombre in GROSORES:
            self.grosor = nombre

    def registrar(self, nombre, permiso, datos=None):
        nombre = " ".join(str(nombre or "").split())[:30]
        if not nombre or nombre == DESCONOCIDO or permiso is not True:
            raise ValueError("Falta el nombre o el permiso")
        self.registro_persona = {"nombre": nombre, "huellas": [], "tiempo": 0.0,
                                 "datos": {k: " ".join(str((datos or {}).get(k) or "").split()) for k in CAMPOS}}

    @property
    def necesita_huellas(self):
        return bool(self.personas.caras or self.registro_persona)

    def _caras(self, p, dt):
        r = self.registro_persona
        if r:
            r["tiempo"] += dt
            # Solo con una persona delante: así no se guarda la cara de otra por error.
            if len(p.caras) == 1 and p.caras[0].huella is not None:
                r["huellas"].append(p.caras[0].huella)
            if len(r["huellas"]) >= MUESTRAS:
                self.personas.registrar(r["nombre"], r["huellas"], r["datos"])
                self.avisar(f"Hola, {r['nombre']}", "bien")
                self.registro_persona = None
            elif r["tiempo"] > 40:
                self.avisar("No pude registrar la cara. Ponte sola delante y con luz.", "alerta")
                self.registro_persona = None
        antes, self.vistas = self.vistas, []
        for c in p.caras:
            nombre, parecido = None, 0
            if not self.personas.caras:
                pass
            elif c.huella is not None:
                nombre, parecido = self.personas.buscar(c.huella)
            else:  # entre cálculos, el nombre sigue a la cara más cercana
                cerca = min(antes, key=lambda a: abs(a["x"] - c.x) + abs(a["y"] - c.y), default=None)
                cerca = cerca if cerca and abs(cerca["x"] - c.x) + abs(cerca["y"] - c.y) < 0.15 else None
                if cerca:
                    nombre, parecido = cerca["nombre"], cerca["parecido"]
            self.vistas.append({"x": round(c.x, 3), "y": round(c.y, 3), "nombre": nombre, "parecido": parecido})
        # Prueba de vida sencilla: una foto impresa no parpadea.
        quien = self.vistas[0]["nombre"] if self.vistas else None
        if quien is None or quien != (antes[0]["nombre"] if antes else None):
            self.vida, self.vivo = s.Parpadeo(), False
        elif p.cara and self.vida.actualizar(p.cara.parpado, dt):
            self.vivo = True

    def ficha(self):
        v = self.vistas[0] if self.vistas else None
        if not v or not v["nombre"]:
            return None
        datos = self.personas.fichas.get(v["nombre"], {})
        return {"nombre": v["nombre"], "parecido": v["parecido"], **datos,
                "verificada": self.vivo and v["nombre"] != DESCONOCIDO}

    # ---------- manos: ayuda, calculadora y objetos ----------
    def zona_teclado(self):
        return 0.45, 0.05, 0.52, 0.66

    def tecla_en(self, x, y):
        x0, y0, an, al = self.zona_teclado()
        col, fil = (x - x0) / an * 4, (y - y0) / al * 5
        return TECLAS[int(fil)][int(col)] if 0 <= col < 4 and 0 <= fil < 5 else None

    def _signos(self, p, dt):
        """Calculadora con gestos: aquí 👍, ✌️ y ✋ son teclas, no órdenes."""
        tecla = self.gesto_tecla.actualizar(g.tecla_de_manos([m.puntos for m in p.manos]), dt)
        if tecla == "cerrar":
            self.accion("calculadora")
        elif tecla:
            self.pulsar(tecla)
        self.puntero.reiniciar()
        self.tecla_encima = None

    def _manos(self, p, dt):
        self._mirar_objetos(p, dt)
        if self.calc_abierta and self.calc_gestos:
            for c in (self.gesto_ayuda, self.gesto_calc, self.gesto_filtro):
                c.actualizar(None, dt)
            self._signos(p, dt)
            if self.calc_abierta:
                return
            # Al cerrar con las dos manos abiertas, no se debe pedir ayuda sin querer.
            self.gesto_ayuda.gesto, self.gesto_ayuda.usado = "palma", True
            return
        if self.pizarra:
            # Al dibujar, las manos solo dibujan: ni calculadora, ni filtros, ni ayuda.
            for c in (self.gesto_ayuda, self.gesto_calc, self.gesto_filtro):
                c.reiniciar()
            if self.modo_pizarra == "objeto":
                self._pintar_objeto(p.pincel, dt)
            else:
                self._pintar(p.manos, dt)
            return
        vistos = [g.reconocer(m.puntos) for m in p.manos]
        # Con un objeto en la mano no se leen gestos: la postura de los dedos engaña.
        libre = not p.en_mano
        if self.gesto_ayuda.actualizar("palma" if libre and "palma" in vistos else None, dt):
            self.accion("ayuda")
        victoria = "victoria" if libre and "victoria" in vistos else None
        if not self.config["conductor"] and self.gesto_calc.actualizar(victoria, dt):
            self.accion("calculadora")
        pulgar = "pulgar" if libre and "pulgar" in vistos else None
        if self.gesto_filtro.actualizar(pulgar, dt):
            i = self.filtros.index(self.filtro)
            self.elegir_filtro(self.filtros[(i + 1) % len(self.filtros)])
        if self.calc_abierta and p.manos and not victoria:
            m = p.manos[0]
            clic = self.puntero.actualizar(*m.indice, g.pinza(m.puntos), dt)
            self.tecla_encima = self.tecla_en(*self.puntero.pos)
            if clic and self.tecla_encima:
                self.pulsar(self.tecla_encima)
        else:
            self.puntero.reiniciar()
            self.tecla_encima = None

    def _mirar_objetos(self, p, dt):
        self.objetos = p.objetos
        # Un objeto cuenta si se ve 1 s; se suelta si falta 2 s (YOLO falla a ratos).
        for nombre in p.en_mano:
            self._objetos.setdefault(nombre, {"visto": 0.0, "falta": 0.0})
        for nombre, o in list(self._objetos.items()):
            if nombre in p.en_mano:
                antes, o["visto"], o["falta"] = o["visto"], o["visto"] + dt, 0.0
                if antes < 1 <= o["visto"] and self.fase == "midiendo":
                    self._evento(nombre, "Objeto")
            else:
                o["falta"] += dt
                if o["falta"] > 2:
                    del self._objetos[nombre]
        self.en_mano = [n for n, o in self._objetos.items() if o["visto"] >= 1]

    def _pintar(self, manos, dt):
        """☝️ pinta. Con dos dedos, la mano abierta o el puño no pinta: solo mueve el cursor."""
        if not manos:
            # Si la mano se pierde un instante, no corta la línea.
            self._sin_mano += dt
            if self._sin_mano > 0.25:
                self._terminar_trazo()
                self.dedo, self._duda = None, 0.0
            return
        self._sin_mano = 0.0
        # Con dos manos a la vista sigue a la que ya estaba dibujando.
        m = manos[0] if self.dedo is None else min(
            manos, key=lambda m: abs(m.indice[0] - self.dedo[0]) + abs(m.indice[1] - self.dedo[1]))
        x, y = m.indice
        px, py = self.dedo or (x, y)
        lejos = max(abs(x - px), abs(y - py))
        if lejos > 0.25:
            self._terminar_trazo()
            px, py = x, y
        a = 1 - 2.718 ** (-(6 + 110 * lejos) * dt)  # quieto = firme, rápido = sin retraso
        self.dedo = (px + a * (x - px), py + a * (y - py))
        pintaba = self._trazo is not None
        if g.senala(m.puntos, pintaba) == pintaba:
            self._duda = 0.0
        else:
            # Para empezar hay que estar seguro; para parar, reacciona casi al momento.
            self._duda += dt
            if self._duda >= (0.06 if pintaba else 0.15):
                self._duda = 0.0
                if pintaba:
                    self._terminar_trazo(recortar=0.12)
                else:
                    self._trazo = self._trazo_nuevo()
        if self._trazo is not None:
            self._punto_medido(*self.dedo, dt)

    def _punto_medido(self, x, y, dt):
        """Añade el punto y recuerda cuándo, para poder quitar los últimos."""
        self._reloj += dt
        n = len(self._trazo)
        self._punto(self._trazo, x, y)
        if n == 0:
            self._marcas = []
        if len(self._trazo) > n:
            self._marcas.append(self._reloj)

    def _terminar_trazo(self, recortar=0.0):
        """Acaba la línea: quita el final (el gesto de parar mueve el dedo) y la suaviza."""
        t, self._trazo = self._trazo, None
        if t is None:
            return
        while recortar and len(t) > 2 and self._marcas and self._marcas[-1] > self._reloj - recortar:
            t.pop()
            self._marcas.pop()
        if len(t) < 2:
            self.trazos = [k for k in self.trazos if k[1] is not t]
            return
        t[1:-1] = [tuple(sum(q[k] for q in v) / len(v) for k in (0, 1))
                   for v in (t[max(0, i - 2):i + 3] for i in range(1, len(t) - 1))]

    def _trazo_nuevo(self):
        while self.trazos and sum(len(t[1]) for t in self.trazos) >= MAX_PUNTOS:
            self.trazos.pop(0)
        puntos = []
        self.trazos.append((COLORES[self.color], puntos, GROSORES[self.grosor]))
        return puntos

    @staticmethod
    def _punto(trazo, x, y):
        if not trazo or abs(x - trazo[-1][0]) + abs(y - trazo[-1][1]) > 0.003:
            trazo.append((x, y))

    def _pintar_objeto(self, pincel, dt):
        """El centro del objeto es la punta del lápiz. Solo pinta mientras se mantiene espacio."""
        if pincel is None:
            self._terminar_trazo()
            self.pincel = None
            return
        x, y, nombre = pincel
        if self.pincel is None:
            self.pincel = (x, y, nombre)
        px, py, _ = self.pincel
        lejos = max(abs(x - px), abs(y - py))
        if lejos > 0.2:
            self._terminar_trazo()
            px, py = x, y  # ha saltado a otro sitio: no une los dos puntos
        a = 1 - 2.718 ** (-(9 + 160 * lejos) * dt)  # quita el temblor sin quedarse atrás
        x, y = px + a * (x - px), py + a * (y - py)
        self.pincel = (x, y, nombre)
        if not self.lapiz:
            self._terminar_trazo()
            return
        if self._trazo is None:
            self._trazo = self._trazo_nuevo()
        self._punto_medido(x, y, dt)

    def raton(self, puntos, nuevo):
        """Puntos dibujados con el ratón o con el dedo en una pantalla táctil."""
        if not self.pizarra or not isinstance(puntos, list) or len(puntos) > 500:
            return
        limpios = [(min(max(float(x), 0.0), 1.0), min(max(float(y), 0.0), 1.0)) for x, y in puntos]
        if nuevo or self._raton is None:
            self._raton = self._trazo_nuevo()
        for x, y in limpios:
            self._punto(self._raton, x, y)

    def _calibrar(self):
        self.fase, self.calibrador = "calibrando", s.Calibrador(self.config["distancia_cm"])
        self.avisar("Siéntate recta y mira la pantalla")

    def cambiar_config(self, datos):
        self.config = validar(datos, self.config)
        if self.config["conductor"]:
            self.calc_abierta = self.pizarra = False
            self.filtro = "nada"
        if self.ruta_config:
            self.ruta_config.write_text(json.dumps(self.config, indent=2), "utf-8")

    # ---------- cada fotograma ----------
    def procesar(self, p, dt):
        dt = min(max(dt, 0.0), 1.0)  # si el PC se suspende no suma horas
        self.cara, self.luz = p.cara, p.luz
        self._caras(p, dt)
        if self.fase != "calibrando":
            self._manos(p, dt)
        if self.fase == "calibrando":
            ref = self.calibrador.actualizar(p.cara, dt)
            if ref:
                self.ref, self.fase = ref, "midiendo"
                self._reiniciar()
                self.avisar("Listo. Yo te cuido la vista y la espalda.")
        elif self.fase == "midiendo":
            self._medir(p, dt)

    def _medir(self, p, dt):
        if self.reloj().replace(second=0, microsecond=0) != self.minuto:
            self._guardar_minuto()
        c, m = p.cara, self.m
        mal = dict.fromkeys(self.alarmas, False)
        if self.trago.actualizar(p.bebida_en_boca, dt):
            self.hoy["agua"] += 1
            self._bueno("Agua", "¡Bien! Has bebido agua")

        if c is None and not p.bebida_en_boca:
            self.distancia = self.postura = None
            self.parpadeo.olvidar()
            self.fuera += dt
            if self.fuera >= s.LEVANTARSE and not self.descanso_contado:
                self.descanso_contado = True
                if self.sentada >= 600:
                    self._bueno("Descanso", "Buen descanso")
                self.sentada = 0.0
                self.alarmas["Levántate"] = s.Alarma(s.SENTADA_MAX, 600)
        else:
            self.fuera, self.descanso_contado = 0.0, False
            self.sentada += dt
            m["presente"] += dt
            m["luz"] += p.luz * dt
            mal["Poca luz"] = p.luz < s.LUZ_MIN
            mal["Levántate"] = True
        conductor = self.config["conductor"]
        suceso = self.fatiga.actualizar(c, self.ref.cara, dt, conductor)
        if suceso == "ojos":
            self._evento("Ojos cerrados", "Aviso")
            self.avisar("¡Despierta! Tienes los ojos cerrados.", "peligro", sistema=True)
        elif suceso == "bostezo":
            self._evento("Bostezo", "Aviso")
            self.avisar("Has bostezado. " + ("Para en un lugar seguro y descansa." if conductor
                                             else "Haz una pausa."), "alerta")
        mirando = False
        if c is not None:
            self.distancia = self.ref.distancia(c)
            mirando = abs(c.giro - self.ref.cara.giro) < 30
            m["distancia"] += self.distancia * dt
            m["con_cara"] += dt
            mal["Muy cerca"] = self.distancia < s.CERCA_CM
            m["cerca"] += dt * mal["Muy cerca"]
            # Al girar mucho la cabeza la medida de la postura no es fiable.
            self.postura = self.ref.problema_postura(c) if mirando else None
            mal["Mala postura"] = self.postura is not None
            m["postura_mala"] += dt * mal["Mala postura"]
            # Al mirar abajo el párpado baja y parecería un parpadeo.
            if mirando and c.altura - self.ref.cara.altura > -15:
                m["ojos"] += dt
                m["parpadeos"] += self.parpadeo.actualizar(c.parpado, dt)
                ritmo = self.parpadeo.por_minuto
                mal["Pocos parpadeos"] = ritmo is not None and ritmo < s.PARPADEOS_MIN
                m["pocos"] = m["pocos"] or mal["Pocos parpadeos"]
            else:
                self.parpadeo.olvidar()
        self._vista(mirando, dt)
        mal["Descansa la vista"] = self.vista > 0

        if conductor:
            mal = dict.fromkeys(mal, False)
            mal["Móvil al conducir"] = "Móvil" in p.en_mano
            abajo = c is not None and c.altura - self.ref.cara.altura < -22
            mal["No miras al frente"] = self.fuera < 30 and (not mirando or abajo)

        self.silencio = max(0.0, self.silencio - dt)
        for tipo, alarma in self.alarmas.items():
            if alarma.actualizar(mal[tipo], dt):
                self._evento(tipo, "Aviso")
                self.avisar(TEXTOS[tipo], "alerta", voz=self.silencio == 0, sistema=tipo in SOLO_CONDUCTOR)
                if self.silencio == 0:
                    self.silencio = self.ENTRE_VOCES

    def _vista(self, mirando, dt):
        if mirando:
            self.lejos = 0.0
            self.vista += dt
            return
        self.lejos += dt
        if self.lejos >= s.VISTA_DESCANSO and self.vista:
            if self.alarmas["Descansa la vista"].activa:
                self._bueno("Descanso de vista", "Vista descansada")
            self.vista = 0.0
            self.alarmas["Descansa la vista"] = s.Alarma(s.VISTA_CADA, 300)

    # ---------- un registro por minuto ----------
    def _nuevo_minuto(self):
        self.minuto = self.reloj().replace(second=0, microsecond=0)
        self.m = dict(presente=0.0, con_cara=0.0, distancia=0.0, cerca=0.0, postura_mala=0.0,
                      ojos=0.0, parpadeos=0, luz=0.0, pocos=False)

    def _guardar_minuto(self):
        m = self.m
        if self.fase == "midiendo" and m["con_cara"] >= 5:
            luz = m["luz"] / m["presente"]
            self.datos.minutos({
                "momento": self.minuto.isoformat(" "), "sesion": self.sesion,
                "presente_s": round(m["presente"], 1),
                "distancia_cm": round(m["distancia"] / m["con_cara"], 1),
                "parpadeos": m["parpadeos"], "ojos_s": round(m["ojos"], 1),
                "postura_mala_s": round(m["postura_mala"], 1), "cerca_s": round(m["cerca"], 1),
                "luz": round(luz, 1),
                "nota": s.nota(m["presente"], m["postura_mala"], m["cerca"], m["pocos"], luz)})
            self.hoy = self.datos.hoy()
        self._nuevo_minuto()

    # ---------- lo que se manda a la web ----------
    def estado(self):
        mide = self.fase == "midiendo"
        r, ayuda = self.registro_persona, self.gesto_ayuda.progreso
        c = self.cara
        return {
            "filtro": self.filtro, "fuerza": round(100 * self.fuerza), "analisis": self.analisis, "ficha": self.ficha(),
            "pizarra": {"abierta": self.pizarra, "color": self.color, "hay": bool(self.trazos),
                        "modo": self.modo_pizarra, "lapiz": self.lapiz, "grosor": self.grosor,
                        "objeto": self.pincel[2] if self.pincel else None,
                        "cursor": None if not self.pizarra else self.dedo if self.modo_pizarra == "mano"
                        else self.pincel[:2] if self.pincel else None, "pinta": self._trazo is not None},
            "medidas": {"giro": round(c.giro), "altura": round(c.altura), "inclinacion": round(c.inclinacion),
                        "ojos": round(100 * (1 - c.parpado)), "boca": round(100 * c.boca),
                        "sonrisa": round(100 * c.sonrisa)} if c and self.analisis else None,
            "objetos": [{"nombre": o.nombre, "x": round((o.caja[0] + o.caja[2]) / 2, 3),
                         "y": round(max(o.caja[1], 0.07), 3), "mano": o.en_mano, "conf": round(100 * o.confianza)} for o in self.objetos],
            "alarma": mide and self.fatiga.alarma,
            "cara_gesto": gesto_de_cara(self.cara, self.fatiga) if mide and self.cara else None,
            "sueno": self.fatiga.nivel if mide else None, "bostezos": len(self.fatiga.bostezos),
            "en_mano": self.en_mano, "ayuda": round(ayuda, 2) if ayuda > 0.15 else 0,
            "vistas": [v for v in self.vistas if v["nombre"]], "personas": sorted(self.personas.caras),
            "registrando": r and {"nombre": r["nombre"], "progreso": len(r["huellas"]) / MUESTRAS},
            "calc": {"abierta": self.calc_abierta, "texto": self.calc.texto, "anterior": self.calc.anterior,
                     "error": self.calc.error, "zona": self.zona_teclado(), "encima": self.tecla_encima,
                     "cursor": self.puntero.pos if self.calc_abierta else None,
                     "cerrada": self.puntero.cerrada, "clic": self.ultimo_clic, "gestos": self.calc_gestos,
                     "gesto": {"tecla": self.gesto_tecla.gesto, "progreso": round(self.gesto_tecla.progreso, 2),
                               "hecho": self.gesto_tecla.usado}
                     if self.calc_abierta and self.calc_gestos and self.gesto_tecla.gesto else None},
            "fase": self.fase, "cara": self.cara is not None,
            "calibrado": self.calibrador.progreso if self.fase == "calibrando" else 0,
            "distancia": round(self.distancia) if mide and self.distancia else None,
            "cerca_cm": s.CERCA_CM, "postura": self.postura if mide else None,
            "parpadeos": self.parpadeo.por_minuto if mide else None,
            "parpadeos_total": self.parpadeo.total if mide else 0,
            "parpadeos_min": s.PARPADEOS_MIN,
            "luz": None if self.luz is None else round(self.luz), "luz_min": s.LUZ_MIN,
            "vista": round(self.vista), "vista_max": s.VISTA_CADA,
            "sentada": round(self.sentada), "sentada_max": s.SENTADA_MAX,
            "activas": [t for t, a in self.alarmas.items() if a.activa] if mide else [],
            "hoy": self.hoy, "registro": list(self.registro),
            "avisos": list(self.avisos), "config": self.config,
        }
