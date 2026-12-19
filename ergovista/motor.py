"""Lee la cámara, analiza cada fotograma y actualiza el núcleo."""
import sys
import threading
import time

import cv2


class Motor:
    def __init__(self, nucleo, vision, fuente=0):
        self.nucleo, self.vision, self.fuente = nucleo, vision, fuente
        self.lock = threading.RLock()   # protege el núcleo (web + cámara)
        self.hay_foto = threading.Condition()
        self.jpg, self.numero, self.fps, self.error = None, 0, 0.0, ""
        self.vivo = True

    def _abrir(self):
        if isinstance(self.fuente, str):
            return cv2.VideoCapture(self.fuente)
        cam = cv2.VideoCapture(self.fuente, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)
        cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cam

    def bucle(self):
        cam, inicio, antes = None, time.monotonic(), time.monotonic()
        while self.vivo:
            if cam is None:
                cam = self._abrir()
            ok, img = cam.read()
            if not ok:
                cam.release()
                cam = None
                if not isinstance(self.fuente, str):
                    self.error = "No encuentro la cámara. Cierra Zoom, Teams u otras apps que la usen."
                    time.sleep(1.5)
                    antes = time.monotonic()
                continue
            self.error = ""
            if img.shape[1] > 960:
                img = cv2.resize(img, (960, round(img.shape[0] * 960 / img.shape[1])))
            img = cv2.flip(img, 1)
            ahora = time.monotonic()
            with self.lock:
                n = self.nucleo
                self.vision.reconocer, self.vision.filtro, self.vision.malla = \
                    n.necesita_huellas, n.filtro, n.analisis
                self.vision.fuerza = n.fuerza
                self.vision.trazos = [(c, list(t), w) for c, t, w in n.trazos if len(t) > 1]
                self.vision.seguir = n.pizarra and n.modo_pizarra == "objeto"
            p = self.vision.mirar(img, ahora - inicio)
            dt, antes = ahora - antes, ahora
            with self.lock:
                self.nucleo.procesar(p, dt)
            self.fps = 0.9 * self.fps + 0.1 / max(dt, 0.001)
            jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
            with self.hay_foto:
                self.jpg, self.numero = jpg, self.numero + 1
                self.hay_foto.notify_all()
            time.sleep(max(0.0, 1 / 30 - (time.monotonic() - ahora)))
        if cam is not None:
            cam.release()

    def fotos(self):
        visto = 0
        while self.vivo:
            with self.hay_foto:
                self.hay_foto.wait_for(lambda: self.numero != visto, timeout=2)
                if self.jpg is None or self.numero == visto:
                    continue
                visto, jpg = self.numero, self.jpg
            yield b"--foto\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"

    def estado(self):
        with self.lock:
            e = self.nucleo.estado()
        return {**e, "fps": round(self.fps), "error": self.error}
