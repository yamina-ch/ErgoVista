"""Detecta sueño: ojos cerrados, bostezos y porcentaje de tiempo con los ojos cerrados."""
from collections import deque

# Segundos con los ojos cerrados antes de la alarma.
OJOS_NORMAL, OJOS_CONDUCTOR = 3.0, 1.5
# Al mirar el teclado el párpado baja. En el PC se espera más para no equivocarse.
OJOS_MIRANDO_ABAJO = 8.0
DESPIERTA = 0.5      # segundos con los ojos abiertos para parar la alarma
MAX_SIN_CARA = 30.0  # si la cabeza cae y no se ve la cara, la alarma sigue este tiempo
BOSTEZO = 2.0


class Fatiga:
    VENTANA = 60.0

    def __init__(self):
        self.cerrados = self.abiertos = self.sin_cara = self.boca = 0.0
        self.alarma, self.reloj = False, 0.0
        self.trozos, self.bostezos = deque(), deque()

    def actualizar(self, cara, base, dt, conductor=False):
        """Devuelve None, 'ojos' o 'bostezo'."""
        self.reloj += dt
        while self.trozos and self.trozos[0][0] < self.reloj - self.VENTANA:
            self.trozos.popleft()
        while self.bostezos and self.bostezos[0] < self.reloj - 600:
            self.bostezos.popleft()
        if cara is None:
            self.sin_cara += dt
            if self.sin_cara > (MAX_SIN_CARA if self.alarma else 1.0):
                self.alarma, self.cerrados = False, 0.0
            self.boca = 0.0
            return None
        self.sin_cara = 0.0
        cerrado = cara.parpado > max(0.5, base.parpado + 0.25)
        self.trozos.append((self.reloj, dt, cerrado))
        if cerrado:
            self.cerrados, self.abiertos = self.cerrados + dt, 0.0
        else:
            self.abiertos += dt
            if self.abiertos >= (DESPIERTA if self.alarma else 0.15):
                self.alarma, self.cerrados = False, 0.0

        abajo = cara.altura - base.altura < -18
        limite = OJOS_CONDUCTOR if conductor else OJOS_MIRANDO_ABAJO if abajo else OJOS_NORMAL
        if not self.alarma and cerrado and self.cerrados >= limite:
            self.alarma = True
            return "ojos"

        # Un bostezo es la boca muy abierta un rato; hablar la abre y la cierra.
        if cara.boca > 0.55:
            antes, self.boca = self.boca, self.boca + dt
            if antes < BOSTEZO <= self.boca:
                self.bostezos.append(self.reloj)
                return "bostezo"
        else:
            self.boca = 0.0
        return None

    @property
    def porcentaje_cerrados(self):
        total = sum(t[1] for t in self.trozos)
        return 100 * sum(t[1] for t in self.trozos if t[2]) / total if total >= 20 else None

    @property
    def nivel(self):
        if self.alarma:
            return "dormida"
        p = self.porcentaje_cerrados
        return "cansada" if (p is not None and p > 15) or len(self.bostezos) >= 3 else "despierta"


def gesto_de_cara(cara, fatiga):
    """Describe lo que hace la cara. No intenta adivinar emociones."""
    if fatiga.cerrados > 0.5:
        return "Ojos cerrados"
    if cara.boca > 0.55:
        return "Boca abierta"
    if cara.sonrisa > 0.45:
        return "Sonrisa"
    return "Neutra"
