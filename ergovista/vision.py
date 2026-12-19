"""Cara y manos con MediaPipe, objetos con YOLOv8 y reconocimiento con SFace."""
import threading
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import onnxruntime as ort
from mediapipe.tasks.python import BaseOptions, vision

from . import filtros
from .gestos import puntos_2d, tamano
from .nucleo import CaraVista, Mano, ObjetoVisto, Percepcion
from .salud import Cara
from .seguidor import Seguidor

MODELOS = Path(__file__).resolve().parent.parent / "modelos"
OJOS = [[33, 160, 158, 133, 153, 144], [362, 385, 387, 263, 373, 380]]
AGUA, AMBAR = (194, 214, 79), (84, 180, 255)


HUESOS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
          (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]
# Objetos que se pueden coger, de los 80 que conoce YOLOv8.
OBJETOS = {24: "Mochila", 25: "Paraguas", 26: "Bolso", 32: "Pelota", 38: "Raqueta", 39: "Botella",
           40: "Copa", 41: "Taza o vaso", 42: "Tenedor", 43: "Cuchillo", 44: "Cuchara", 45: "Bol",
           46: "Plátano", 47: "Manzana", 48: "Sándwich", 49: "Naranja", 50: "Brócoli", 51: "Zanahoria",
           52: "Perrito caliente", 53: "Pizza", 54: "Dónut", 55: "Tarta", 64: "Ratón", 65: "Mando",
           66: "Teclado", 67: "Móvil", 73: "Libro", 74: "Reloj", 76: "Tijeras", 77: "Peluche",
           78: "Secador", 79: "Cepillo de dientes"}
# Objetos que YOLOv8 no conoce. YOLOE se preparó con esta lista escrita en palabras.
# Tiene 33 clases más (mano, cara, puerta...) que solo sirven para no confundirse.
EXTRAS = dict(enumerate([
    "Bolígrafo", "Lápiz", "Cuaderno", "Papel", "Vaso", "Lata", "Llaves", "Gafas", "Gafas de sol",
    "Auriculares", "Auriculares", "Mando de consola", "Calculadora", "Tarjeta", "Cartera", "Plato",
    "Galleta", "Cepillo de pelo", "Peine", "Pintalabios", "Brocha", "Mechero", "Medicina", "Pañuelo",
    "Cable", "Cargador", "Cinta adhesiva", "Juguete", "Flor", "Gorro", "Micrófono", "Cámara"]))
BEBIDAS = {"Botella", "Copa", "Taza o vaso", "Vaso", "Lata"}


def _sesion(nombre, hilos=2):
    op = ort.SessionOptions()
    op.intra_op_num_threads, op.log_severity_level = hilos, 3
    return ort.InferenceSession((MODELOS / nombre).read_bytes(), op, providers=["CPUExecutionProvider"])


class Yolo:
    TAMANO = 480

    def __init__(self, archivo, nombres, clases, minimo):
        self.red, self.nombres, self.clases, self.minimo = _sesion(archivo), nombres, clases, minimo
        self.entrada = self.red.get_inputs()[0].name

    def detectar(self, bgr):
        """Lista de (nombre, (x1, y1, x2, y2), confianza) con posiciones entre 0 y 1."""
        al, an = bgr.shape[:2]
        n = self.TAMANO
        e = n / max(al, an)
        chica = cv2.resize(bgr, (round(an * e), round(al * e)))
        lienzo = np.full((n, n, 3), 114, np.uint8)
        lienzo[: chica.shape[0], : chica.shape[1]] = chica
        x = cv2.cvtColor(lienzo, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32) / 255
        sal = self.red.run(None, {self.entrada: x})[0][0].T
        notas = sal[:, 4:4 + self.clases]
        conf, cual = notas.max(axis=1), notas.argmax(axis=1)
        ok = (conf > self.minimo) & np.isin(cual, list(self.nombres))
        sal, conf, cual = sal[ok], conf[ok], cual[ok]
        if not len(sal):
            return []
        cajas = np.column_stack([sal[:, 0] - sal[:, 2] / 2, sal[:, 1] - sal[:, 3] / 2, sal[:, 2], sal[:, 3]])
        quedan = cv2.dnn.NMSBoxes(cajas.tolist(), conf.tolist(), self.minimo, 0.5)
        return [(self.nombres[int(cual[i])],
                 (float(cajas[i, 0] / e / an), float(cajas[i, 1] / e / al),
                  float((cajas[i, 0] + cajas[i, 2]) / e / an), float((cajas[i, 1] + cajas[i, 3]) / e / al)),
                 float(conf[i]))
                for i in np.array(quedan).ravel().astype(int)]


def _parecidas(a, b):
    x = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    menor = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return x * y > 0.6 * menor


class DetectorObjetos:
    """Dos modelos en un hilo aparte, para no frenar el vídeo."""

    def __init__(self):
        self.normal = Yolo("objetos_yolov8s.onnx", OBJETOS, 80, 0.3)
        self.extra = Yolo("objetos_yoloe.onnx", EXTRAS, 65, 0.3)
        self.objetos, self._extras, self._turno = [], [], 0
        self.resultado = (0, [], None)  # número, objetos y la marca que se mandó con la imagen
        self._imagen, self._nueva = None, threading.Event()
        threading.Thread(target=self._bucle, daemon=True).start()

    def detectar(self, bgr, con_extra=True):
        normales = self.normal.detectar(bgr)
        if con_extra:
            self._extras = self.extra.detectar(bgr)
        return normales + [o for o in self._extras if not any(_parecidas(o[1], n[1]) for n in normales)]

    def mandar(self, bgr, marca=None):
        if not self._nueva.is_set():
            self._imagen, self._marca = bgr.copy(), marca
            self._nueva.set()

    def _bucle(self):
        while True:
            self._nueva.wait()
            try:
                self._turno += 1
                self.objetos = self.detectar(self._imagen, self._turno % 2 == 0)
                self.resultado = (self._turno, self.objetos, self._marca)
            except Exception as e:
                print(f"Aviso: falló la detección de objetos: {e}")
                self.objetos = []
            self._nueva.clear()


def cogido(caja, manos):
    """Un objeto está en la mano si la mano lo toca. La caja de la mano se agranda un poco,
    porque al coger algo los dedos quedan tapados."""
    x1, y1, x2, y2 = caja
    if (x2 - x1) * (y2 - y1) > 0.6:
        return False
    for m in manos:
        (a1, b1), (a2, b2) = m.min(0), m.max(0)
        mx, my = 0.2 * (a2 - a1), 0.2 * (b2 - b1)
        if min(x2, a2 + mx) > max(x1, a1 - mx) and min(y2, b2 + my) > max(y1, b1 - my):
            return True
    return False


class Huellas:
    """Convierte una cara en 128 números con el modelo SFace de OpenCV."""

    MODELO = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                       [41.5493, 92.3655], [70.7299, 92.2041]], np.float32)

    def __init__(self):
        self.red = _sesion("face_recognition_sface_2021dec.onnx")
        self.entrada = self.red.get_inputs()[0].name

    def sacar(self, bgr, p):
        al, an = bgr.shape[:2]

        def punto(*ids):
            return [np.mean([p[i].x for i in ids]) * an, np.mean([p[i].y for i in ids]) * al]

        puntos = np.array([punto(33, 133), punto(362, 263), punto(1), punto(61), punto(291)], np.float32)
        m, _ = cv2.estimateAffinePartial2D(puntos, self.MODELO, method=cv2.LMEDS)
        if m is None:
            return None
        cara = cv2.cvtColor(cv2.warpAffine(bgr, m, (112, 112)), cv2.COLOR_BGR2RGB)
        x = cara.transpose(2, 0, 1)[None].astype(np.float32)
        return self.red.run(None, {self.entrada: x})[0].ravel()


def leer_cara(r, i=0):
    if len(r.face_landmarks) <= i:
        return None
    t = np.array(r.facial_transformation_matrixes[i])  # posición y giro de la cabeza, en cm
    m = t[:3, :3] / np.linalg.norm(t[:3, :3], axis=0)
    b = {c.category_name: c.score for c in r.face_blendshapes[i]}
    return Cara(
        z=float(abs(t[2, 3])), y=float(t[1, 3]),
        giro=float(np.degrees(np.arctan2(m[0, 2], m[2, 2]))),
        altura=float(np.degrees(np.arcsin(np.clip(m[1, 2], -1, 1)))),
        inclinacion=float(np.degrees(np.arctan2(m[1, 0], m[1, 1]))),
        parpado=(b["eyeBlinkLeft"] + b["eyeBlinkRight"]) / 2,
        boca=b["jawOpen"], sonrisa=(b["mouthSmileLeft"] + b["mouthSmileRight"]) / 2,
    )


class Vision:
    CADA_OBJETO, CADA_HUELLA, MEMORIA_MANO = 0.35, 0.5, 2.0

    def __init__(self):
        # Los modelos se leen como bytes: funciona en carpetas con tildes o ñ.
        def base(nombre):
            return BaseOptions(model_asset_buffer=(MODELOS / nombre).read_bytes())

        modo = vision.RunningMode.VIDEO
        self.cara = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=base("face_landmarker.task"), running_mode=modo, num_faces=3,
            output_face_blendshapes=True, output_facial_transformation_matrixes=True))
        self.manos = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=base("hand_landmarker.task"), running_mode=modo, num_hands=2,
            min_hand_detection_confidence=0.5))
        self.detector, self.huellas = DetectorObjetos(), Huellas()
        self._ms, self._t_objeto, self._t_huella = -1, -1.0, -1.0
        self._boca, self._boca_t = None, -9.0
        self._manos, self._manos_t = [], -9.0
        self.filtro, self.fuerza, self.malla, self.trazos = "nada", 1.0, False, []
        self.seguir, self.seguidor, self._visto, self._antes = False, Seguidor(), 0, None
        self.reconocer = False  # solo se calculan huellas si hay alguien registrado o registrándose

    def mirar(self, bgr, segundos):
        """bgr ya viene en modo espejo. Dibuja encima y devuelve lo que ve."""
        al, an = bgr.shape[:2]
        self._ms = max(self._ms + 1, int(segundos * 1000))
        if segundos - self._t_objeto >= self.CADA_OBJETO:
            self._t_objeto = segundos
            self.detector.mandar(bgr, self.seguidor.recorrido.copy())
        luz = float(cv2.cvtColor(cv2.resize(bgr, (64, 36)), cv2.COLOR_BGR2GRAY).mean()) / 2.55
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        rc = self.cara.detect_for_video(img, self._ms)
        rm = self.manos.detect_for_video(img, self._ms)

        # La cara más grande es la persona que usa el programa.
        orden = sorted(range(len(rc.face_landmarks)), key=lambda i: -self._ancho(rc.face_landmarks[i]))
        con_huella = self.reconocer and segundos - self._t_huella >= self.CADA_HUELLA
        if con_huella:
            self._t_huella = segundos
        caras = []
        for i in orden:
            p = rc.face_landmarks[i]
            caras.append(CaraVista(p[10].x, p[10].y, self.huellas.sacar(bgr, p) if con_huella else None))

        manos = [Mano(puntos_2d(m, an / al), (m[8].x, m[8].y)) for m in rm.hand_landmarks]
        manos.sort(key=lambda m: -tamano(m.puntos))
        if orden:
            p = rc.face_landmarks[orden[0]]
            self._boca, self._boca_t = (p[13].x, p[13].y), segundos

        # Se recuerda dónde estaba la mano: el objeto puede taparla del todo.
        if rm.hand_landmarks:
            self._manos = [np.array([(q.x, q.y) for q in m]) for m in rm.hand_landmarks]
            self._manos_t = segundos
        cerca = self._manos if segundos - self._manos_t < self.MEMORIA_MANO else []
        bebiendo, vistos = False, []
        for nombre, caja, conf in self.detector.objetos:
            vistos.append(ObjetoVisto(nombre, caja, cogido(caja, cerca), conf))
            # El vaso puede tapar la cara: la última boca vista vale 3 segundos.
            if nombre in BEBIDAS and self._boca and segundos - self._boca_t < 3:
                (x1, y1, x2, y2), (bx, by) = caja, self._boca
                bebiendo |= x1 - 0.02 < bx < x2 + 0.02 and y1 - 0.04 < by < y2 + 0.02
        pincel = self._pincel(bgr, vistos, segundos)
        self._dibujar(bgr, rc, rm, vistos)
        return Percepcion(leer_cara(rc, orden[0]) if orden else None, luz, bebiendo, manos,
                          sorted({o.nombre for o in vistos if o.en_mano}), caras, vistos, pincel)

    def _pincel(self, bgr, vistos, segundos):
        """Centro del objeto con el que se dibuja, seguido en cada fotograma."""
        dt = min(segundos - self._antes, 0.5) if self._antes is not None else 0.0
        self._antes = segundos
        s = self.seguidor
        if not self.seguir:
            if s.caja is not None or s.antes is not None:
                s.reiniciar()
            return None
        e = 480 / bgr.shape[1]
        s.mover(cv2.cvtColor(cv2.resize(bgr, None, fx=e, fy=e, interpolation=cv2.INTER_AREA),
                             cv2.COLOR_BGR2GRAY), dt)
        numero, _, marca = self.detector.resultado
        if numero != self._visto and marca is not None:
            self._visto = numero
            s.corregir([(o.nombre, o.caja, o.confianza, o.en_mano) for o in vistos], marca)
        return (*s.centro, s.nombre) if s.caja is not None else None

    @staticmethod
    def _ancho(p):
        return abs(p[454].x - p[234].x) + abs(p[152].y - p[10].y)

    def _dibujar(self, bgr, rc, rm, objetos):
        al, an = bgr.shape[:2]
        caras = [np.array([(q.x * an, q.y * al) for q in p]) for p in rc.face_landmarks]
        if self.filtro != "nada":
            filtros.aplicar(bgr, self.filtro, caras, self._ms / 1000, self.fuerza)
        if self.malla and self.filtro != "privado":
            for p in caras:
                filtros.malla(bgr, p)
        if self.filtro == "nada":  # con un filtro la imagen queda limpia, para la foto
            for p in caras:
                for ojo in OJOS:
                    cv2.polylines(bgr, [p[ojo].astype(np.int32)], True, AGUA, 2, cv2.LINE_AA)
            for m in rm.hand_landmarks:
                q = np.array([(k.x * an, k.y * al) for k in m], np.int32)
                cv2.polylines(bgr, list(q[np.array(HUESOS)]), False, AGUA, 2, cv2.LINE_AA)
            for o in objetos:
                x1, y1, x2, y2 = o.caja
                cv2.rectangle(bgr, (int(x1 * an), int(y1 * al)), (int(x2 * an), int(y2 * al)),
                              AMBAR if o.en_mano else (200, 170, 150), 2)
        for color, puntos, grosor in self.trazos:
            t = [np.round(np.array(puntos) * (an, al) * 16).astype(np.int32)]
            cv2.polylines(bgr, t, False, color, max(1, round(grosor * an / 960)), cv2.LINE_AA, 4)
