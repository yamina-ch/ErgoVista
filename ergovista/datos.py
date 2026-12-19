"""Guarda las medidas en SQLite y las pasa a CSV para Power BI. Nunca guarda imágenes."""
import csv
import os
import sqlite3
import threading
from datetime import date

MINUTOS = ["momento", "sesion", "presente_s", "distancia_cm", "parpadeos", "ojos_s",
           "postura_mala_s", "cerca_s", "luz", "nota", "origen"]
EVENTOS = ["momento", "sesion", "tipo", "clase", "origen"]


class Datos:
    def __init__(self, carpeta, origen="real"):
        self.carpeta, self.origen = carpeta, origen
        carpeta.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(carpeta / "ergovista.db"), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute("""CREATE TABLE IF NOT EXISTS minutos(
                momento TEXT, sesion TEXT, presente_s REAL, distancia_cm REAL, parpadeos INTEGER,
                ojos_s REAL, postura_mala_s REAL, cerca_s REAL, luz REAL, nota INTEGER, origen TEXT)""")
            self._db.execute("""CREATE TABLE IF NOT EXISTS eventos(
                momento TEXT, sesion TEXT, tipo TEXT, clase TEXT, origen TEXT)""")
            self._db.execute("CREATE INDEX IF NOT EXISTS i_min ON minutos(momento)")
            self._db.execute("CREATE INDEX IF NOT EXISTS i_eve ON eventos(momento)")

    def _meter(self, tabla, columnas, filas):
        with self._lock, self._db:
            self._db.executemany(
                f"INSERT INTO {tabla} VALUES({','.join('?' * len(columnas))})",
                [[{**f, "origen": self.origen}[c] for c in columnas] for f in filas])

    def minutos(self, *filas):
        self._meter("minutos", MINUTOS, filas)

    def eventos(self, *filas):
        self._meter("eventos", EVENTOS, filas)

    def hoy(self, dia=None):
        dia = (dia or date.today()).isoformat()
        with self._lock:
            s, n = self._db.execute(
                "SELECT COALESCE(SUM(presente_s),0), SUM(nota*presente_s)/SUM(presente_s) "
                "FROM minutos WHERE substr(momento,1,10)=?", (dia,)).fetchone()
            agua = self._db.execute("SELECT COUNT(*) FROM eventos WHERE tipo='Agua' AND "
                                    "substr(momento,1,10)=?", (dia,)).fetchone()[0]
        return {"minutos": round(s / 60), "nota": None if n is None else round(n), "agua": agua}

    def exportar(self):
        """Escribe los CSV. Primero en otro archivo, para no dejar nunca uno a medias."""
        for tabla, columnas in (("minutos", MINUTOS), ("eventos", EVENTOS)):
            final = self.carpeta / f"{tabla}.csv"
            temporal = final.with_suffix(".tmp")
            with self._lock:
                extra = ", ROW_NUMBER() OVER (PARTITION BY sesion ORDER BY momento)" if tabla == "minutos" else ""
                filas = self._db.execute(
                    f"SELECT {','.join(columnas)}{extra} FROM {tabla} ORDER BY momento").fetchall()
            with open(temporal, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(columnas + (["minuto_sesion"] if extra else []))
                w.writerows(filas)
            os.replace(temporal, final)

    def cerrar(self):
        self._db.close()
