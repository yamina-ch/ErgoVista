"""Las reglas: distancia, postura, parpadeo, descansos y agua. Sin cámara ni web."""
from collections import deque
from dataclasses import dataclass
from statistics import median

# Límites fáciles de cambiar. Son orientativos: no es un producto médico.
CERCA_CM = 45          # más cerca que esto es demasiado
BAJADA_CM = 5          # la cabeza ha bajado: espalda encorvada
INCLINADA_GRADOS = 12  # cabeza hacia un hombro
PARPADEOS_MIN = 8      # por minuto
LUZ_MIN = 22           # 0 negro, 100 blanco
VISTA_CADA = 20 * 60   # regla 20-20-20: cada 20 min...
VISTA_DESCANSO = 20    # ...20 segundos mirando lejos
SENTADA_MAX = 50 * 60
LEVANTARSE = 120       # segundos fuera que cuentan como descanso


@dataclass
class Cara:
    z: float = 60.0         # distancia que calcula MediaPipe (sin ajustar)
    y: float = 0.0          # altura de la cabeza
    giro: float = 0.0
    altura: float = 0.0     # positivo = mira hacia arriba
    inclinacion: float = 0.0
    parpado: float = 0.0    # 0 abierto, 1 cerrado
    boca: float = 0.0       # 1 muy abierta
    sonrisa: float = 0.0


class Calibrador:
    """Aprende tu postura buena durante 4 segundos."""

    SEGUNDOS = 4.0

    def __init__(self, distancia_cm):
        self.real, self.caras, self.tiempo = distancia_cm, [], 0.0

    @property
    def progreso(self):
        return min(self.tiempo / self.SEGUNDOS, 1.0)

    def actualizar(self, cara, dt):
        if cara is None:
            return None
        self.caras.append(cara)
        self.tiempo += dt
        if self.tiempo < self.SEGUNDOS or len(self.caras) < 10:
            return None
        m = {k: median(getattr(c, k) for c in self.caras) for k in Cara.__dataclass_fields__}
        return Referencia(Cara(**m), self.real / m["z"])


@dataclass
class Referencia:
    cara: Cara
    escala: float  # corrige el error de cada cámara

    def distancia(self, c):
        return c.z * self.escala

    def problema_postura(self, c):
        if abs(c.inclinacion - self.cara.inclinacion) > INCLINADA_GRADOS:
            return "inclinada"
        if (self.cara.y - c.y) * self.escala > BAJADA_CM:
            return "encorvada"
        return None


class Parpadeo:
    """Cuenta parpadeos. Usa dos límites para no contar dos veces el mismo."""

    CERRADO, ABIERTO, MAX = 0.5, 0.3, 0.6
    VENTANA = 60.0

    def __init__(self):
        self.reloj, self.cerrado_desde, self.total = 0.0, None, 0
        self.momentos = deque()

    def actualizar(self, parpado, dt):
        self.reloj += dt
        hecho = False
        if self.cerrado_desde is None and parpado > self.CERRADO:
            self.cerrado_desde = self.reloj
        elif self.cerrado_desde is not None and parpado < self.ABIERTO:
            # Cerrar los ojos mucho rato no es parpadear.
            hecho = self.reloj - self.cerrado_desde <= self.MAX
            self.cerrado_desde = None
        if hecho:
            self.total += 1
            self.momentos.append(self.reloj)
        while self.momentos and self.momentos[0] < self.reloj - self.VENTANA:
            self.momentos.popleft()
        return hecho

    def olvidar(self):
        self.cerrado_desde = None

    @property
    def por_minuto(self):
        """None hasta tener un minuto entero de datos."""
        return len(self.momentos) if self.reloj >= self.VENTANA else None


class Alarma:
    """Avisa si algo malo dura, y no repite hasta pasado un rato."""

    PERDON = 1.0

    def __init__(self, espera, repetir):
        self.espera, self.repetir = espera, repetir
        self.tiempo, self.bien, self.callada = 0.0, 0.0, 0.0

    @property
    def activa(self):
        return self.tiempo >= self.espera

    def actualizar(self, mal, dt):
        # La pausa entre avisos sigue aunque el problema se vaya y vuelva.
        self.callada = max(0.0, self.callada - dt)
        if mal:
            self.bien = 0.0
            self.tiempo += dt
            if self.activa and self.callada < 1e-6:
                self.callada = self.repetir
                return True
        else:
            self.bien += dt
            if self.bien >= self.PERDON:
                self.tiempo = 0.0
        return False


class Trago:
    """Un vaso o botella junto a la boca un momento = has bebido."""

    def __init__(self, minimo=0.8, pausa=20.0):
        self.minimo, self.pausa, self.tiempo, self.espera = minimo, pausa, 0.0, 0.0

    def actualizar(self, en_boca, dt):
        self.espera = max(0.0, self.espera - dt)
        self.tiempo = self.tiempo + dt if en_boca else 0.0
        if self.tiempo >= self.minimo and self.espera == 0:
            self.espera = self.pausa
            return True
        if en_boca and self.espera:
            self.espera = self.pausa  # el mismo trago largo no cuenta dos veces
        return False


def nota(presente, postura_mala, cerca, pocos_parpadeos, luz):
    """Nota de 0 a 100: postura 40, distancia 30, parpadeo 20, luz 10."""
    if presente <= 0:
        return 0
    return round(100 - 40 * min(postura_mala / presente, 1) - 30 * min(cerca / presente, 1)
                 - 20 * bool(pocos_parpadeos) - 10 * (luz < LUZ_MIN))
