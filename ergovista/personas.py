"""Reconoce a las personas registradas con su permiso. A los demás: "Desconocido".

Una cara se guarda como 128 números, nunca como foto, y solo en tu PC. Los datos de la
ficha los escribe la propia persona: el programa no busca ni adivina nada sobre nadie.
"""
import json
from datetime import date

import numpy as np

MUESTRAS = 15
PARECIDO = 0.42  # el modelo recomienda 0,363; más alto = menos confusiones
DESCONOCIDO = "Desconocido"
CAMPOS = ("ocupacion", "nota")


def unitario(v):
    v = np.asarray(v, dtype=np.float32).ravel()
    return v / (np.linalg.norm(v) + 1e-9)


class Personas:
    def __init__(self, ruta):
        self.ruta, self.caras, self.fichas = ruta, {}, {}
        if ruta.exists():
            try:
                for n, v in json.loads(ruta.read_text("utf-8")).items():
                    v = {"huella": v} if isinstance(v, list) else v  # formato de la versión anterior
                    self.caras[n] = unitario(v["huella"])
                    self.fichas[n] = {k: str(v.get(k, "")) for k in (*CAMPOS, "alta")}
            except (ValueError, TypeError, AttributeError, KeyError):
                print("Aviso: no se pudo leer personas.json.")
                self.caras, self.fichas = {}, {}

    def _guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(
            {n: {**self.fichas[n], "huella": [round(float(x), 5) for x in v]} for n, v in self.caras.items()},
            ensure_ascii=False), "utf-8")

    def registrar(self, nombre, huellas, datos=None):
        self.caras[nombre] = unitario(np.mean([unitario(h) for h in huellas], axis=0))
        self.fichas[nombre] = {**{k: str((datos or {}).get(k) or "")[:80] for k in CAMPOS},
                               "alta": date.today().strftime("%d/%m/%Y")}
        self._guardar()

    def borrar(self, nombre):
        if self.caras.pop(nombre, None) is not None:
            self.fichas.pop(nombre, None)
            self._guardar()

    def buscar(self, huella):
        """Devuelve (nombre, parecido de 0 a 100)."""
        if huella is None or not self.caras:
            return DESCONOCIDO, 0
        h = unitario(huella)
        mejor = max(self.caras, key=lambda n: float(self.caras[n] @ h))
        p = float(self.caras[mejor] @ h)
        return (mejor, round(100 * min(p, 1))) if p >= PARECIDO else (DESCONOCIDO, 0)
