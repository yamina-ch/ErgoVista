"""Reconoce gestos con los 21 puntos de la mano que da MediaPipe."""
import numpy as np

_DEDOS = [(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]


def puntos_2d(mano, aspecto):
    """Pasa los puntos a una escala igual en x e y (la imagen no es cuadrada)."""
    return np.array([[p.x * aspecto, p.y] for p in mano], dtype=float)


def _dist(a, b):
    return float(np.hypot(*(a - b)))


def tamano(p):
    """Tamaño de la mano. Vale con la mano de frente o de lado."""
    return max(_dist(p[0], p[9]), _dist(p[5], p[17]) * 1.3, 1e-6)


def _angulo(a, b, c):
    u, v = a - b, c - b
    cos = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9)
    return float(np.degrees(np.arccos(np.clip(cos, -1, 1))))


def dedos_abiertos(p):
    """[pulgar, índice, medio, anular, meñique]. Funciona con la mano girada."""
    pulgar = _angulo(p[2], p[3], p[4]) > 145 and _dist(p[4], p[5]) > 0.45 * tamano(p)
    otros = [
        _angulo(p[m], p[f], p[t]) > 150 and _dist(p[t], p[0]) > 1.08 * _dist(p[f], p[0])
        for m, f, t in _DEDOS
    ]
    return [pulgar, *otros]


def reconocer(p):
    """Devuelve el nombre del gesto o None."""
    pul, ind, med, anu, men = dedos_abiertos(p)
    t = tamano(p)
    derecha = (p[0][1] - p[9][1]) > 0.6 * t  # la mano apunta hacia arriba
    if ind and med and anu and men:
        return "palma" if pul and derecha else None
    if ind and med and not anu and not men:
        return "victoria" if derecha else None
    if ind and men and not med and not anu:
        return "rock" if derecha else None
    if pul and men and not ind and not med and not anu:
        return "llamada"
    if pul and not (ind or med or anu or men):
        sube = p[2][1] - p[4][1]
        if sube > 0.35 * t and sube > abs(p[4][0] - p[2][0]) and p[4][1] < p[5][1:].min():
            return "pulgar"
    return None


def senala(p, ya_pintaba=False):
    """☝️ Solo el índice levantado. El pulgar y el meñique dan igual: a veces engañan.

    Si ya estaba pintando es menos exigente con el índice, para que la línea no se corte
    cuando el dedo apunta un poco hacia la cámara.
    """
    _, ind, med, anu, _ = dedos_abiertos(p)
    if med or anu:
        return False
    if ind:
        return True
    punta = _dist(p[8], p[0])
    return ya_pintaba and punta > 1.02 * _dist(p[6], p[0]) and punta > 1.15 * _dist(p[12], p[0])


def pinza(p):
    """Distancia entre las puntas del pulgar y del índice (0 = juntas)."""
    return _dist(p[4], p[8]) / tamano(p)


def tecla_de_mano(p):
    """Signos de la calculadora (idea de CalcCam) y números contando dedos. None = no está claro.

    Devuelve "0".."5", "+", "−", "×", "÷", "=", "," o "⌫".
    """
    t = tamano(p)
    pul, ind, med, anu, men = dedos_abiertos(p)
    largos = [ind, med, anu, men]
    juntos = _dist(p[8], p[20]) / t
    eje = p[12] - p[0]
    # 90 = la mano apunta arriba, 0 = tumbada, negativo = apunta abajo.
    angulo = float(np.degrees(np.arctan2(-eje[1], abs(eje[0]))))

    if pinza(p) < 0.32 and med and anu and men:
        return ","                                   # 👌
    if all(largos):
        if angulo >= 60:
            return "5" if pul else "4"
        if juntos < 0.85 and -20 < angulo < 14:
            return "−"                               # mano plana tumbada
        if juntos < 0.85 and 18 < angulo < 50:
            return "÷"                               # mano plana en diagonal
        return None
    curvas = [_angulo(p[m], p[f], p[u]) for m, f, u in _DEDOS]
    if all(95 < c < 160 for c in curvas) and juntos < 0.7 \
            and _dist(p[4], p[12]) > 0.55 * t and _dist(p[4], p[5]) > 0.5 * t:
        return "×"                                   # mano en forma de C
    if not any(largos):
        sube = (p[2][1] - p[4][1]) / t
        if pul and sube > 0.4:
            return "="                               # 👍
        if pul and sube < -0.4:
            return "⌫"                               # 👎
        return None if pul else "0"                  # ✊
    if largos == [True, False, False, False]:
        dedo = p[8] - p[5]
        if -dedo[1] < 0.7 * np.hypot(*dedo):
            return None                              # el índice tiene que apuntar arriba
        return "+" if pul else "1"
    if angulo < 45:
        return None
    if largos == [True, True, False, False]:
        return "3" if pul else "2"
    if largos == [True, True, True, False] and not pul:
        return "3"
    return None


def tecla_de_manos(manos):
    """Con dos manos se suman los dedos: 5 + 3 = 8. Los diez dedos cierran la calculadora."""
    teclas = [t for t in map(tecla_de_mano, manos) if t]
    if len(teclas) == 2 and all(t.isdigit() for t in teclas):
        total = int(teclas[0]) + int(teclas[1])
        return "cerrar" if total == 10 else str(total)
    return teclas[0] if len(teclas) == 1 else None


class Confirmador:
    """Un gesto solo vale si se mantiene un tiempo, y hay que soltarlo para repetirlo.

    Usa segundos y no fotogramas: funciona igual en un PC lento que en uno rápido.
    """

    def __init__(self, segundos=0.9, hueco=0.25):
        self.segundos, self.hueco = segundos, hueco
        self.reiniciar()

    def reiniciar(self):
        self.gesto, self.tiempo, self.perdido, self.usado = None, 0.0, 0.0, False

    @property
    def progreso(self):
        return 0.0 if self.usado or not self.gesto else min(self.tiempo / self.segundos, 1.0)

    def actualizar(self, gesto, dt):
        if gesto is not None and gesto == self.gesto:
            self.perdido = 0.0
            if not self.usado:
                self.tiempo += dt
                if self.tiempo >= self.segundos:
                    self.usado = True
                    return gesto
        elif self.gesto is not None:
            self.perdido += dt  # perdona fallos cortos de detección
            if self.perdido > self.hueco:
                self.reiniciar()
                self.gesto = gesto
        else:
            self.gesto, self.tiempo = gesto, 0.0
        return None


class Puntero:
    """Mueve un cursor con el índice. Juntar pulgar e índice es hacer clic."""

    CERRAR, ABRIR, CONGELAR = 0.22, 0.36, 0.45

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.pos, self.cerrada, self.lista = None, True, False  # hay que abrir la pinza antes del primer clic

    def actualizar(self, x, y, apertura, dt, congelar=True):
        if self.pos is None:
            self.pos = (x, y)
        elif apertura > self.CONGELAR or not congelar:  # al cerrar la pinza el cursor se queda quieto
            lejos = np.hypot(x - self.pos[0], y - self.pos[1])
            rapidez = 6 + 120 * lejos  # quieto = estable, rápido = sin retraso
            a = 1 - np.exp(-rapidez * dt)
            self.pos = (self.pos[0] + a * (x - self.pos[0]), self.pos[1] + a * (y - self.pos[1]))
        if not self.cerrada and apertura < self.CERRAR:
            self.cerrada = True
            return True
        if self.cerrada and apertura > self.ABRIR:
            self.cerrada, self.lista = False, True
        return False
