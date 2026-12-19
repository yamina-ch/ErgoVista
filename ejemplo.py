"""Crea 45 días de datos INVENTADOS para ver el panel de Power BI lleno.

Van a otra carpeta (datos_ejemplo) y llevan la marca "simulado".
"""
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from ergovista.datos import Datos
from ergovista.salud import PARPADEOS_MIN, nota


def crear(carpeta, hoy=None, dias=45, semilla=7):
    azar, hoy = random.Random(semilla), hoy or date.today()
    (carpeta / "ergovista.db").unlink(missing_ok=True)
    minutos, eventos = [], []
    for d in range(dias, 0, -1):
        dia, mejora = hoy - timedelta(days=d), (dias - d) / dias  # va mejorando con los avisos
        finde = dia.weekday() >= 5
        if azar.random() < (0.55 if finde else 0.05):
            continue
        bloques = [(17, 120)] if finde else [(9, 150), (12, 70), (16, 130), (20, 80)]
        for hora, dura in bloques:
            if azar.random() < 0.15:
                continue
            inicio = datetime.combine(dia, time(hora, azar.randrange(40)))
            sesion = inicio.strftime("%Y%m%d-%H%M%S")
            for i in range(int(dura * azar.uniform(0.6, 1.1))):
                t = inicio + timedelta(minutes=i)
                cansancio = min(i / 110, 1) * 0.5 + max(0, t.hour - 15) / 14
                malo = max(0.0, 0.10 + 0.45 * cansancio - 0.25 * mejora + azar.gauss(0, 0.12))
                distancia = 61 - 11 * cansancio + 4 * mejora + azar.gauss(0, 4)
                cerca = min(60.0, max(0.0, (47 - distancia) * 9))
                parpadeos = max(2, round(azar.gauss(16 - 7 * cansancio + 2 * mejora, 2.5)))
                luz = max(8, azar.gauss(52 if t.hour < 18 else 30, 6))
                postura = min(60.0, 60 * malo)

                def evento(tipo, clase="Aviso"):
                    s = t + timedelta(seconds=azar.randrange(60))
                    eventos.append({"momento": s.isoformat(" "), "sesion": sesion, "tipo": tipo, "clase": clase})

                minutos.append({
                    "momento": t.isoformat(" "), "sesion": sesion, "presente_s": 60.0,
                    "distancia_cm": round(distancia, 1), "parpadeos": parpadeos, "ojos_s": 60.0,
                    "postura_mala_s": round(postura, 1), "cerca_s": round(cerca, 1), "luz": round(luz, 1),
                    "nota": nota(60, postura, cerca, parpadeos < PARPADEOS_MIN, luz)})
                if postura > 24 and azar.random() < 0.35:
                    evento("Mala postura")
                if cerca > 15 and azar.random() < 0.4:
                    evento("Muy cerca")
                if parpadeos < PARPADEOS_MIN and azar.random() < 0.3:
                    evento("Pocos parpadeos")
                if luz < 22 and azar.random() < 0.1:
                    evento("Poca luz")
                if i and i % 20 == 0:
                    evento("Descansa la vista")
                    if azar.random() < 0.35 + 0.5 * mejora:
                        evento("Descanso de vista", "Bueno")
                if i and i % 50 == 0:
                    evento("Levántate")
                if azar.random() < 0.02 * cansancio:
                    evento("Bostezo")
                if azar.random() < 0.004 * cansancio:
                    evento("Ojos cerrados")
                if azar.random() < 0.02:
                    evento(azar.choices(["Móvil", "Taza o vaso", "Botella", "Libro", "Manzana"], [8, 4, 4, 2, 1])[0], "Objeto")
                if azar.random() < 0.012 + 0.012 * mejora:
                    evento("Agua", "Bueno")
            if azar.random() < 0.4 + 0.5 * mejora:
                evento("Descanso", "Bueno")
    datos = Datos(carpeta, "simulado")
    datos.minutos(*minutos)
    datos.eventos(*eventos)
    datos.exportar()
    datos.cerrar()
    return len(minutos), len(eventos)


if __name__ == "__main__":
    print("Filas creadas (minutos, eventos):", crear(Path(__file__).resolve().parent / "datos_ejemplo"))
