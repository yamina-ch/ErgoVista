"""Sigue un objeto en cada fotograma para poder dibujar con él.

YOLO solo mira unas 3 veces por segundo. Entre medias se sigue el movimiento de la imagen
dentro del objeto (flujo óptico), que es muy rápido.
"""
import cv2
import numpy as np

# Se llevan puestos: no sirven de lápiz.
PUESTOS = {"Gorro", "Gafas", "Gafas de sol", "Auriculares", "Mochila", "Reloj"}


class Seguidor:
    PERDIDO = 1.3    # segundos sin ver el objeto para soltarlo...
    AGUANTA = 4.0    # ...o más, si el flujo óptico lo sigue bien (YOLO falla a ratos)
    MOVIDO = 0.07    # si algo se mueve tanto, alguien lo tiene cogido

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.nombre, self.caja, self.antes = None, None, None
        self.recorrido = np.zeros(2)  # movimiento total seguido
        self.sin_ver, self.primeros, self.firme = 0.0, {}, False

    @property
    def centro(self):
        if self.caja is None:
            return None
        x1, y1, x2, y2 = self.caja
        return (x1 + x2) / 2, (y1 + y2) / 2

    def mover(self, gris, dt):
        """Un paso por fotograma. gris: imagen pequeña en grises."""
        antes, self.antes = self.antes, gris
        if self.caja is None:
            return
        self.sin_ver += dt
        if self.sin_ver > (self.AGUANTA if self.firme else self.PERDIDO):
            self.nombre, self.caja = None, None
            return
        self.firme = False
        if antes is None or antes.shape != gris.shape:
            return
        al, an = gris.shape
        x1, y1, x2, y2 = self.caja
        # Solo la parte central: los bordes de la caja son fondo.
        mx, my = 0.18 * (x2 - x1), 0.18 * (y2 - y1)
        a, b = max(0, int((x1 + mx) * an)), max(0, int((y1 + my) * al))
        c, d = min(an, int((x2 - mx) * an)), min(al, int((y2 - my) * al))
        if c - a < 6 or d - b < 6:
            return
        puntos = cv2.goodFeaturesToTrack(antes[b:d, a:c], 40, 0.01, 3)
        if puntos is None:
            return
        puntos = puntos + np.array([a, b], np.float32)
        fin, ok, _ = cv2.calcOpticalFlowPyrLK(antes, gris, puntos, None, winSize=(21, 21), maxLevel=3)
        vuelta, ok2, _ = cv2.calcOpticalFlowPyrLK(gris, antes, fin, None, winSize=(21, 21), maxLevel=3)
        bien = (ok.ravel() == 1) & (ok2.ravel() == 1) & (np.abs(vuelta - puntos).reshape(-1, 2).max(1) < 1.5)
        if bien.sum() < 4:
            return
        paso = np.median((fin - puntos).reshape(-1, 2)[bien], axis=0) / (an, al)
        self.firme = bool(bien.sum() >= 10 and bien.mean() > 0.6)
        self.recorrido = self.recorrido + paso
        self.caja = tuple(np.array(self.caja) + np.tile(paso, 2))

    def corregir(self, objetos, recorrido_entonces):
        """Llega un resultado de YOLO, hecho con un fotograma de hace un momento.

        objetos: lista de (nombre, caja, confianza, en_mano).
        """
        retraso = self.recorrido - recorrido_entonces  # lo que se ha movido desde entonces
        utiles = []
        for nombre, caja, conf, mano in objetos:
            x1, y1, x2, y2 = caja
            if nombre in PUESTOS or (x2 - x1) * (y2 - y1) > 0.5:
                continue
            centro = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
            inicio = self.primeros.setdefault(nombre, centro)
            utiles.append((nombre, caja, conf, mano or np.abs(centro - inicio).max() > self.MOVIDO, centro))
        if self.caja is not None:
            esperado = np.array(self.centro) - retraso
            # El mismo sitio vale aunque cambie el nombre: YOLO duda entre "Manzana" y "Pelota".
            cerca = [o for o in utiles if np.hypot(*(o[4] - esperado)) < (0.28 if o[0] == self.nombre else 0.10)]
            if cerca:
                o = min(cerca, key=lambda o: (o[0] != self.nombre, np.hypot(*(o[4] - esperado))))
                nueva, vieja = np.array(o[1]) + np.tile(retraso, 2), np.array(self.caja)
                error = np.abs((nueva - vieja).reshape(2, 2).mean(0)).max()
                # El flujo óptico lleva el movimiento; YOLO solo corrige poco a poco, porque sus
                # cajas cambian de tamaño. Si el error es grande, el flujo se ha perdido: salta.
                peso = 1.0 if error > 0.15 else 0.30 if o[0] == self.nombre else 0.12
                self.caja, self.sin_ver = tuple(vieja + peso * (nueva - vieja)), 0.0
            return
        cogidos = [o for o in utiles if o[3]]
        if cogidos:
            o = max(cogidos, key=lambda o: o[2])
            self.nombre, self.caja, self.sin_ver = o[0], tuple(o[1]), 0.0
