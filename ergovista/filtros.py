"""Filtros para la cara. Los dibujos son propios y se crean con código, sin imágenes."""
import cv2
import numpy as np
from mediapipe.tasks.python.vision import FaceLandmarksConnections as Conexiones

# nombre interno -> texto del botón
FILTROS = {"nada": "Sin filtro", "belleza": "Belleza", "fresca": "Cara fresca", "natural": "Maquillaje natural",
           "nude": "Nude", "bronce": "Bronce", "rojos": "Labios rojos", "gala": "Gala", "glam": "Glam",
           "gotico": "Noche", "pecas": "Pecas", "ojos": "Ojos grandes", "divertida": "Cara divertida",
           "brillos": "Brillos", "gato": "Gato", "flores": "Flores", "corona": "Corona", "gafas": "Gafas",
           "retro": "Foto retro", "neon": "Neón", "comic": "Cómic", "privado": "Cara oculta"}
# Estos tienen barra de intensidad. No cambian la forma de la cara, solo luz y color.
DE_BELLEZA = ("belleza", "fresca", "natural", "nude", "bronce", "rojos", "gala", "glam", "gotico", "pecas")

MALLA = np.array([(c.start, c.end) for c in Conexiones.FACE_LANDMARKS_TESSELATION])
CONTORNO = np.array([(c.start, c.end) for c in Conexiones.FACE_LANDMARKS_CONTOURS])
LABIO_FUERA = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
LABIO_DENTRO = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]

# Los dibujos se hacen en un lienzo donde los ojos están siempre en estos dos puntos.
AN, AL, OJO_A, OJO_B = 800, 900, (320, 520), (480, 520)


def _lienzo():
    return np.zeros((AL, AN, 4), np.uint8)


def _forma(img, puntos, color, borde=None, grosor=5):
    p = [np.array(puntos, np.int32)]
    cv2.fillPoly(img, p, (*color, 255), cv2.LINE_AA)
    if borde:
        cv2.polylines(img, p, True, (*borde, 255), grosor, cv2.LINE_AA)


def _gafas():
    img = _lienzo()
    for x in (315, 485):
        cv2.ellipse(img, (x, 528), (74, 58), 0, 0, 360, (70, 110, 235, 205), -1, cv2.LINE_AA)
        cv2.ellipse(img, (x, 528), (74, 58), 0, 0, 360, (52, 27, 20, 255), 11, cv2.LINE_AA)
        cv2.ellipse(img, (x - 22, 506), (24, 12), -25, 0, 360, (235, 240, 255, 170), -1, cv2.LINE_AA)
    cv2.ellipse(img, (400, 522), (18, 12), 0, 180, 360, (52, 27, 20, 255), 11, cv2.LINE_AA)
    for x, fin in ((243, 208), (557, 592)):
        cv2.line(img, (x, 515), (fin, 505), (52, 27, 20, 255), 11, cv2.LINE_AA)
    return img


def _corona():
    img, oro, borde = _lienzo(), (70, 190, 250), (30, 110, 180)
    _forma(img, [(230, 290), (205, 130), (290, 205), (345, 95), (400, 190), (455, 95), (510, 205),
                 (595, 130), (570, 290)], oro, borde, 7)
    cv2.rectangle(img, (228, 268), (572, 308), (45, 150, 225, 255), -1, cv2.LINE_AA)
    for x, c in ((270, (194, 214, 79)), (335, (89, 111, 255)), (400, (194, 214, 79)), (465, (89, 111, 255)),
                 (530, (194, 214, 79))):
        cv2.circle(img, (x, 288), 13, (*c, 255), -1, cv2.LINE_AA)
    for x, y in ((205, 130), (345, 95), (455, 95), (595, 130)):
        cv2.circle(img, (x, y), 15, (*oro, 255), -1, cv2.LINE_AA)
        cv2.circle(img, (x, y), 15, (*borde, 255), 4, cv2.LINE_AA)
    return np.roll(img, 45, axis=0)  # un poco más abajo, apoyada en el pelo


def _gato():
    img, pelo, rosa = _lienzo(), (60, 75, 95), (170, 160, 245)
    for s in (-1, 1):
        def q(x, y, s=s):
            return 400 + s * x, y
        _forma(img, [q(205, 350), q(225, 130), q(60, 270)], pelo, (35, 42, 55), 6)
        _forma(img, [q(187, 305), q(203, 180), q(100, 265)], rosa)
        for dy in (-22, 0, 22):
            cv2.line(img, q(65, 645 + dy // 2), q(215, 625 + dy * 2), (245, 245, 245, 255), 5, cv2.LINE_AA)
    _forma(img, [(376, 606), (424, 606), (400, 636)], rosa, (90, 80, 190), 3)
    return img


def _flores():
    img = _lienzo()
    tonos = [(150, 130, 250), (90, 190, 255), (235, 190, 130), (190, 150, 240), (110, 210, 250)]
    sitios = [(a, 400 + int(200 * np.cos(np.radians(a))), 420 - int(165 * np.sin(np.radians(a))))
              for a in range(20, 161, 20)]
    for _, x, y in sitios:
        for d in (-1, 1):
            cv2.ellipse(img, (x + d * 34, y + 12), (26, 11), d * 25, 0, 360, (85, 140, 80, 255), -1, cv2.LINE_AA)
    for i, (_, x, y) in enumerate(sitios):
        r = 22 if i % 2 else 28
        for k in range(5):
            t = np.radians(72 * k - 90)
            cv2.circle(img, (x + int(r * np.cos(t)), y + int(r * np.sin(t))), int(r * 0.72),
                       (*tonos[i % 5], 255), -1, cv2.LINE_AA)
        cv2.circle(img, (x, y), int(r * 0.5), (70, 205, 250, 255), -1, cv2.LINE_AA)
    return img


_HACER = {"gafas": _gafas, "corona": _corona, "gato": _gato, "flores": _flores}
_hechos = {}


def _encaje(p):
    """Matriz que lleva el lienzo de los dibujos a la cara."""
    a, b = (p[33] + p[133]) / 2, (p[362] + p[263]) / 2
    # Al girar la cabeza los ojos se ven más juntos: la altura de la cara evita que el dibujo encoja.
    escala = max(np.hypot(*(b - a)), 0.43 * np.hypot(*(p[152] - p[10]))) / (OJO_B[0] - OJO_A[0])
    t = np.arctan2(b[1] - a[1], b[0] - a[0])
    c, s = escala * np.cos(t), escala * np.sin(t)
    centro, medio = (a + b) / 2, (np.array(OJO_A) + OJO_B) / 2
    return np.array([[c, -s, centro[0] - c * medio[0] + s * medio[1]],
                     [s, c, centro[1] - s * medio[0] - c * medio[1]]])


def _pegar(bgr, nombre, p):
    """Coloca el dibujo siguiendo la posición, el tamaño y el giro de la cabeza."""
    if nombre not in _hechos:
        _hechos[nombre] = _HACER[nombre]()
    m = _encaje(p)
    esquinas = (m @ np.array([[0, AN, AN, 0], [0, 0, AL, AL], [1, 1, 1, 1]])).T
    x0, y0 = np.maximum(np.floor(esquinas.min(0)), 0).astype(int)
    x1, y1 = np.minimum(np.ceil(esquinas.max(0)), (bgr.shape[1], bgr.shape[0])).astype(int)
    if x1 <= x0 or y1 <= y0:
        return
    m[:, 2] -= (x0, y0)
    capa = cv2.warpAffine(_hechos[nombre], m, (int(x1 - x0), int(y1 - y0)), flags=cv2.INTER_AREA)
    _mezclar(bgr, capa[:, :, :3], capa[:, :, 3], x0, y0)


def _mezclar(bgr, color, alfa, x0=0, y0=0):
    zona = bgr[y0:y0 + alfa.shape[0], x0:x0 + alfa.shape[1]]
    a = alfa[:, :, None].astype(np.uint16)
    zona[:] = ((color.astype(np.uint16) * a + zona.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)


OVALO = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
         148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
OJO = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7],
       [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249])
CEJA = ([70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276])
PARPADO = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 190, 56, 28, 27, 29, 30, 247],
           [263, 466, 388, 387, 386, 385, 384, 398, 362, 414, 286, 258, 257, 259, 260, 467])
PESTANAS = ([133, 173, 157, 158, 159, 160, 161, 246, 33], [362, 398, 384, 385, 386, 387, 388, 466, 263])
# Colores en Lab: tono (a, b), cuánto oscurece y con qué fuerza.
ESTILOS = {
    "natural": dict(labios=(166, 144, 0.12, 0.62), colorete=(158, 146, 0.0, 0.42),
                    sombra=(138, 138, 0.14, 0.45), linea=0.45, rabillo=0.0),
    "glam": dict(labios=(184, 152, 0.26, 0.82), colorete=(162, 145, 0.02, 0.48),
                 sombra=(144, 140, 0.34, 0.65), linea=0.85, rabillo=0.16),
    # contorno: oscurece bajo el pómulo. brillo: aclara donde da la luz. cejas: las define.
    "fresca": dict(labios=(160, 144, 0.02, 0.45), colorete=(160, 146, 0.0, 0.50),
                   sombra=(140, 142, 0.05, 0.25), linea=0.25, rabillo=0.0, brillo=0.10, cejas=0.15),
    "nude": dict(labios=(153, 148, 0.10, 0.70), colorete=(152, 148, 0.0, 0.35),
                 sombra=(142, 146, 0.24, 0.60), linea=0.60, rabillo=0.06, contorno=0.16, brillo=0.10, cejas=0.28),
    "bronce": dict(labios=(156, 154, 0.14, 0.65), colorete=(156, 158, 0.06, 0.50),
                   sombra=(146, 158, 0.28, 0.70), linea=0.60, rabillo=0.06, contorno=0.22, brillo=0.14, cejas=0.28),
    "rojos": dict(labios=(190, 164, 0.36, 0.88), colorete=(154, 144, 0.0, 0.30),
                  sombra=(138, 142, 0.16, 0.45), linea=0.80, rabillo=0.12, contorno=0.12, brillo=0.10, cejas=0.30),
    "gala": dict(labios=(170, 146, 0.24, 0.80), colorete=(157, 146, 0.02, 0.42),
                 sombra=(142, 142, 0.46, 0.80), linea=0.95, rabillo=0.14, contorno=0.26, brillo=0.16, cejas=0.42),
    "gotico": dict(labios=(160, 118, 0.48, 0.80), colorete=(144, 124, 0.06, 0.35),
                   sombra=(142, 112, 0.52, 0.75), linea=0.95, rabillo=0.20),
}


class _Zona:
    """Recorte de la cara en Lab: se cambia el color sin perder la luz, las sombras ni la piel."""

    def __init__(self, bgr, p):
        margen = 0.18 * (p.max(0) - p.min(0))
        (x0, y0), (x1, y1) = p.min(0) - margen, p.max(0) + margen
        self.x0, self.y0 = max(int(x0), 0), max(int(y0), 0)
        self.vista = bgr[self.y0:max(int(y1), 0), self.x0:max(int(x1), 0)]
        self.vale = min(self.vista.shape[:2]) > 24
        self.p = p - (self.x0, self.y0)
        self.ancho = float(np.hypot(*(p[454] - p[234])))
        if self.vale:
            self.lab = cv2.cvtColor(self.vista, cv2.COLOR_BGR2LAB).astype(np.float32)
            # Color de la piel con la luz que hay ahora. El maquillaje se calcula a partir de él:
            # con luz azulada también queda azulado, como el maquillaje de verdad.
            m = np.zeros(self.vista.shape[:2], np.uint8)
            for i in (50, 280, 151):
                cv2.circle(m, tuple(map(int, self.p[i])), max(2, int(self.ancho * 0.05)), 255, -1)
            media = cv2.mean(self.lab, m) if m.any() else (150, 146, 147)
            self.tinte, self.luz_piel = (media[1] - 146, media[2] - 147), media[0]

    def mascara(self, dibujar, borroso):
        m = np.zeros(self.vista.shape[:2], np.uint8)
        dibujar(m)
        k = max(3, int(self.ancho * borroso) | 1)
        return cv2.GaussianBlur(m, (k, k), 0).astype(np.float32) / 255

    def poligonos(self, *listas):
        def dibujar(m):
            for ids in listas:
                cv2.fillPoly(m, [self.p[ids].astype(np.int32)], 255, cv2.LINE_AA)
        return dibujar

    def tenir(self, m, a, b, oscurece, fuerza, sigue_luz=0.6):
        luz = self.lab[:, :, 0]
        m = m * fuerza
        # Con poca luz los colores reales se apagan: así el maquillaje no parece encendido.
        viveza = np.clip(luz / 165, 0.15, 1.0)
        for canal, meta in ((1, a + sigue_luz * self.tinte[0]), (2, b + sigue_luz * self.tinte[1])):
            self.lab[:, :, canal] += m * viveza * (meta - self.lab[:, :, canal])
        self.lab[:, :, 0] = luz * (1 - m * oscurece)

    def guardar(self):
        self.vista[:] = cv2.cvtColor(np.clip(self.lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)


_luz_antes = {}


def _suave(clave, valor):
    """Cambia poco a poco, para que la luz no parpadee entre un fotograma y otro."""
    antes = _luz_antes.get(clave, valor)
    _luz_antes[clave] = antes + 0.12 * (valor - antes)
    return _luz_antes[clave]


def _luz(bgr, p):
    """Si la cara está a oscuras, aclara toda la imagen. Si la luz es azulada (la de una
    pantalla), la hace más cálida. Con buena luz no toca los colores."""
    ovalo = np.zeros((bgr.shape[0] // 4, bgr.shape[1] // 4), np.uint8)
    cv2.fillPoly(ovalo, [(p[OVALO] / 4).astype(np.int32)], 255)
    if not ovalo.any():
        return
    chico = cv2.resize(bgr, (ovalo.shape[1], ovalo.shape[0]), interpolation=cv2.INTER_AREA)
    lab = cv2.mean(cv2.cvtColor(chico, cv2.COLOR_BGR2LAB), ovalo)
    frio = _suave("frio", float(np.clip((139 - lab[2]) / 16, 0, 1)))
    ganancia = np.array([1 - 0.26 * frio, 1 - 0.03 * frio, 1 + 0.24 * frio])
    brillo = cv2.mean(cv2.cvtColor(chico, cv2.COLOR_BGR2GRAY), ovalo)[0]
    gamma = _suave("gamma", float(np.clip(np.log(135 / 255) / np.log(np.clip(brillo, 12, 250) / 255), 0.5, 1.0)))
    x = np.arange(256) / 255
    tabla = np.stack([np.clip(255 * np.clip(x * g, 0, 1) ** gamma, 0, 255) for g in ganancia], 1)
    bgr[:] = cv2.LUT(bgr, tabla.astype(np.uint8)[None])


def _piel(z, fuerza=0.75):
    """Suaviza la piel y el ruido. No toca ojos, cejas ni labios, y no cambia el tono de piel."""
    piel = z.mascara(z.poligonos(OVALO), 0.07)
    detalles = z.mascara(z.poligonos(*OJO, *CEJA, LABIO_FUERA), 0.05)
    m = (piel * (1 - detalles) * fuerza)[:, :, None]
    al, an = z.vista.shape[:2]
    e = min(1.0, 220 / max(al, an))
    chico = cv2.resize(z.vista, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)
    suave = cv2.resize(cv2.bilateralFilter(chico, 9, 32, 7), (an, al), interpolation=cv2.INTER_CUBIC)
    z.lab += m * (cv2.cvtColor(suave, cv2.COLOR_BGR2LAB).astype(np.float32) - z.lab)


def _ojos_vivos(z):
    m = z.mascara(z.poligonos(*OJO), 0.02)
    z.lab[:, :, 0] += m * 0.14 * z.lab[:, :, 0]


def _pintura(z, e):
    def labios(m):
        z.poligonos(LABIO_FUERA)(m)
        # Solo se quita el hueco si la boca está abierta; si no, quedaría una raya.
        if np.hypot(*(z.p[13] - z.p[14])) > 0.02 * z.ancho:
            cv2.fillPoly(m, [z.p[LABIO_DENTRO].astype(np.int32)], 0)

    def mejillas(m):
        for pomulo, oreja in ((205, 234), (425, 454)):
            c = 0.62 * z.p[pomulo] + 0.38 * z.p[oreja]
            d = z.p[oreja] - z.p[pomulo]
            cv2.ellipse(m, tuple(map(int, c)), (int(z.ancho * 0.13), int(z.ancho * 0.07)),
                        float(np.degrees(np.arctan2(d[1], d[0]))), 0, 360, 255, -1)

    def lineas(m):
        ancho = max(1, int(round(z.ancho * 0.011)))
        for ids, dentro in zip(PESTANAS, (133, 362)):
            t = z.p[ids]
            cv2.polylines(m, [t.astype(np.int32)], False, 255, ancho, cv2.LINE_AA)
            if e["rabillo"]:
                fin, largo = t[-1], np.hypot(*(t[-1] - z.p[dentro]))
                u = (t[-1] - z.p[dentro]) / max(largo, 1)
                arriba = np.array([u[1], -u[0]]) if u[0] > 0 else np.array([-u[1], u[0]])
                punta = fin + largo * (e["rabillo"] * 1.5 * u + e["rabillo"] * arriba)
                cv2.fillPoly(m, [np.array([t[-3], fin, punta], np.int32)], 255, cv2.LINE_AA)

    def contorno(m):
        # Del centro de la oreja hacia la boca, y a los lados de la nariz.
        g = max(2, int(z.ancho * 0.06))
        for oreja, hueco in ((177, 207), (401, 427)):
            fin, inicio = (k * z.p[hueco] + (1 - k) * z.p[oreja] for k in (0.7, 0.12))
            cv2.line(m, tuple(map(int, inicio)), tuple(map(int, fin)), 255, g, cv2.LINE_AA)
        for lado in ((193, 198), (417, 420)):
            cv2.line(m, *(tuple(map(int, z.p[i])) for i in lado), 120, max(1, g // 3), cv2.LINE_AA)

    def brillo(m):
        g = max(2, int(z.ancho * 0.035))
        cv2.line(m, *(tuple(map(int, z.p[i])) for i in (6, 195)), 230, g, cv2.LINE_AA)
        for i, ojo in ((117, 227), (346, 447)):
            cv2.line(m, tuple(map(int, z.p[i])), tuple(map(int, 0.45 * z.p[i] + 0.55 * z.p[ojo])), 255, g, cv2.LINE_AA)
        for i in (0, 152, 151):
            cv2.circle(m, tuple(map(int, z.p[i])), g, 110, -1)

    if e.get("contorno"):
        z.lab[:, :, 0] *= 1 - e["contorno"] * z.mascara(contorno, 0.30)
    if e.get("brillo"):
        z.lab[:, :, 0] += e["brillo"] * z.mascara(brillo, 0.17) * z.lab[:, :, 0]
    if e.get("cejas"):
        # Solo oscurece el pelo que ya existe: cuanto más oscuro que la piel, más se marca.
        pelo = np.clip((z.luz_piel - z.lab[:, :, 0] - 12) / 45, 0, 1)
        z.lab[:, :, 0] *= 1 - 1.3 * e["cejas"] * pelo * z.mascara(z.poligonos(*CEJA), 0.06)
    ojos = z.mascara(z.poligonos(*OJO), 0.015)
    z.tenir(z.mascara(mejillas, 0.34), *e["colorete"])
    z.tenir(z.mascara(z.poligonos(*PARPADO), 0.06) * (1 - ojos), *e["sombra"], sigue_luz=0.2)
    z.tenir(z.mascara(lineas, 0.012), 130, 129, 0.85, e["linea"], sigue_luz=0)
    z.tenir(z.mascara(labios, 0.022), *e["labios"])


def _retocar(bgr, p, estilo=None):
    z = _Zona(bgr, p)
    if not z.vale:
        return
    _piel(z)
    _ojos_vivos(z)
    if estilo:
        _pintura(z, ESTILOS[estilo])
    z.guardar()


def _lupa(bgr, centro, radio, fuerza):
    """Agranda (fuerza > 0) o encoge (fuerza < 0) un círculo, con el borde suave."""
    x0, y0 = np.maximum(centro - radio, 0).astype(int)
    x1, y1 = np.minimum(centro + radio, (bgr.shape[1], bgr.shape[0])).astype(int)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    x, y = np.meshgrid(np.arange(x0, x1, dtype=np.float32), np.arange(y0, y1, dtype=np.float32))
    dx, dy = x - centro[0], y - centro[1]
    r = np.clip(1 - (dx * dx + dy * dy) / radio ** 2, 0, 1)
    k = 1 - fuerza * r * r
    zona = bgr[y0:y1, x0:x1]
    zona[:] = cv2.remap(bgr, (centro[0] + dx * k).astype(np.float32), (centro[1] + dy * k).astype(np.float32),
                        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _deformar(bgr, p, nombre):
    ancho = np.hypot(*(p[454] - p[234]))
    ojos = [p[ids].mean(0) for ids in OJO]
    if nombre == "ojos":
        for c in ojos:
            _lupa(bgr, c, 0.27 * ancho, 0.36)
        return
    for c in ojos:
        _lupa(bgr, c, 0.30 * ancho, 0.55)
    _lupa(bgr, p[[61, 291, 13, 14]].mean(0), 0.36 * ancho, 0.50)


def _en_la_cara(p, puntos):
    """Pasa posiciones del lienzo a la cara, con la misma regla que los dibujos."""
    m = _encaje(p)
    return (m[:, :2] @ np.array(puntos, float).T).T + m[:, 2]


def _pecas(bgr, p):
    z = _Zona(bgr, p)
    if not z.vale:
        return
    azar, n = np.random.default_rng(4), 64
    # Más pecas en la nariz y los pómulos, y menos hacia fuera.
    xy = np.column_stack([400 + azar.normal(0, 72, n), azar.normal(588, 15, n)])
    q, t, tono = _en_la_cara(z.p, xy), azar.uniform(0.0025, 0.0062, n), azar.integers(90, 256, n)

    def puntos(m):
        for (x, y), r, k in zip(q, t, tono):
            cv2.circle(m, (int(x * 16), int(y * 16)), max(8, int(r * z.ancho * 16)), int(k), -1, cv2.LINE_AA, 4)
    z.tenir(z.mascara(puntos, 0.01), 152, 158, 0.34, 0.85)
    z.guardar()


def _brillos(bgr, p, tiempo):
    azar = np.random.default_rng(9)
    ang = np.linspace(0, 2 * np.pi, 26, endpoint=False) + azar.uniform(-0.1, 0.1, 26)
    radio = azar.uniform(1.0, 1.5, 26)
    xy = np.column_stack([400 + 235 * radio * np.cos(ang), 560 + 285 * radio * np.sin(ang)])
    capa = np.zeros_like(bgr)
    escala = np.hypot(*(p[454] - p[234])) / 370
    for i, (x, y) in enumerate(_en_la_cara(p, xy)):
        vida = 0.5 + 0.5 * np.sin(tiempo * 4 + i * 1.7)
        r = escala * (10 + 24 * azar.random()) * vida
        color = ((190, 225, 255), (245, 215, 255), (255, 245, 215))[i % 3]
        estrella = [(x + r * (1 if k % 2 == 0 else 0.22) * np.cos(k * np.pi / 4),
                     y + r * (1 if k % 2 == 0 else 0.22) * np.sin(k * np.pi / 4)) for k in range(8)]
        cv2.fillPoly(capa, [np.array(estrella, np.float32).astype(np.int32)], color, cv2.LINE_AA)
    chico = cv2.resize(capa, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    brillo = cv2.resize(cv2.GaussianBlur(chico, (11, 11), 0), (bgr.shape[1], bgr.shape[0]))
    cv2.add(bgr, brillo, dst=bgr)
    cv2.add(bgr, capa, dst=bgr)


def _retro(bgr):
    x = np.arange(256, dtype=np.float32)
    curva = 24 + x * 0.84 + 12 * np.sin((x / 255 - 0.5) * np.pi)
    tabla = np.stack([curva * 0.84 + 10, curva * 0.97, curva * 1.05], 1)
    bgr[:] = cv2.LUT(bgr, np.clip(tabla, 0, 255).astype(np.uint8)[None])
    al, an = bgr.shape[:2]
    y, x = np.ogrid[-1:1:45j, -1:1:80j]
    borde = np.clip(1.12 - 0.42 * (x * x + y * y), 0.35, 1) * 255
    borde = cv2.cvtColor(cv2.resize(borde.astype(np.uint8), (an, al)), cv2.COLOR_GRAY2BGR)
    cv2.multiply(bgr, borde, dst=bgr, scale=1 / 255)


def _lineas(bgr, p, pares, color, grosor):
    cv2.polylines(bgr, list(p[pares].astype(np.int32)), False, color, grosor, cv2.LINE_AA)


def malla(bgr, p):
    _lineas(bgr, p, MALLA, (160, 180, 70), 1)
    _lineas(bgr, p, CONTORNO, (214, 240, 120), 1)


def _neon(bgr, p):
    bgr[:] = cv2.convertScaleAbs(bgr, alpha=0.35)
    chico = np.zeros((bgr.shape[0] // 4, bgr.shape[1] // 4, 3), np.uint8)
    _lineas(chico, p / 4, CONTORNO, (255, 90, 220), 3)
    brillo = cv2.resize(cv2.GaussianBlur(chico, (15, 15), 0), (bgr.shape[1], bgr.shape[0]))
    cv2.addWeighted(bgr, 1, brillo, 1.6, 0, dst=bgr)
    _lineas(bgr, p, CONTORNO, (255, 225, 250), 2)


def _comic(bgr):
    chico = cv2.resize(bgr, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    for _ in range(3):
        chico = cv2.bilateralFilter(chico, 7, 40, 7)
    gris = cv2.medianBlur(cv2.cvtColor(chico, cv2.COLOR_BGR2GRAY), 5)
    bordes = cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 4)
    hsv = cv2.cvtColor(chico, cv2.COLOR_BGR2HSV)
    # Solo la luz va por escalones; si se hace con los colores, salen manchas.
    hsv[:, :, 2] = cv2.LUT(hsv[:, :, 2], np.array([min(255, (i // 36) * 36 + 30) for i in range(256)], np.uint8))
    hsv[:, :, 1] = cv2.convertScaleAbs(hsv[:, :, 1], alpha=1.35)
    dibujo = cv2.bitwise_and(cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR), cv2.cvtColor(bordes, cv2.COLOR_GRAY2BGR))
    bgr[:] = cv2.resize(dibujo, (bgr.shape[1], bgr.shape[0]))


def _privado(bgr, p):
    margen = 0.15 * (p.max(0) - p.min(0))
    x0, y0 = np.maximum(p.min(0) - margen, 0).astype(int)
    x1, y1 = np.minimum(p.max(0) + margen, (bgr.shape[1], bgr.shape[0])).astype(int)
    if x1 > x0 and y1 > y0:
        zona = bgr[y0:y1, x0:x1]
        zona[:] = cv2.resize(cv2.resize(zona, (9, 11), interpolation=cv2.INTER_AREA),
                             (zona.shape[1], zona.shape[0]), interpolation=cv2.INTER_NEAREST)


def aplicar(bgr, nombre, caras, tiempo=0.0, fuerza=1.0):
    """caras: lista de arrays 478x2 en píxeles. fuerza: 0 = sin filtro, 1 = completo."""
    if fuerza < 1 and nombre in DE_BELLEZA:
        original = bgr.copy()
        _aplicar(bgr, nombre, caras, tiempo)
        cv2.addWeighted(bgr, fuerza, original, 1 - fuerza, 0, dst=bgr)
    else:
        _aplicar(bgr, nombre, caras, tiempo)


def _aplicar(bgr, nombre, caras, tiempo):
    if nombre == "comic":
        if caras:
            _luz(bgr, caras[0])
        return _comic(bgr)
    if nombre == "privado":
        for p in caras:
            _privado(bgr, p)
        return None
    if caras and nombre != "neon":
        _luz(bgr, caras[0])
    for i, p in enumerate(caras):
        if nombre == "neon":
            if i == 0:
                _neon(bgr, p)
        elif nombre in ("ojos", "divertida"):
            _retocar(bgr, p)
            _deformar(bgr, p, nombre)
        elif nombre == "gafas":
            _retocar(bgr, p)
            _pegar(bgr, nombre, p)
        elif nombre in _HACER:
            _retocar(bgr, p, "natural")
            _pegar(bgr, nombre, p)
        else:
            _retocar(bgr, p, "natural" if nombre == "brillos" else nombre if nombre in ESTILOS else None)
            if nombre == "pecas":
                _pecas(bgr, p)
            elif nombre == "brillos":
                _brillos(bgr, p, tiempo)
    if nombre == "retro":
        _retro(bgr)
    return None
