"""ErgoVista: la cámara cuida tu vista, tu espalda y tu atención.

    python main.py                  usar la cámara normal
    python main.py --camara 1       usar otra cámara
    python main.py --video v.mp4    usar un vídeo en vez de la cámara
"""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("Necesitas Python 3.11 o más nuevo: https://www.python.org/downloads/")

RAIZ = Path(__file__).resolve().parent


def main():
    a = argparse.ArgumentParser(description="Ergonomía y salud visual con la cámara")
    a.add_argument("--camara", type=int, default=0)
    a.add_argument("--video")
    a.add_argument("--puerto", type=int, default=8766)
    a.add_argument("--sin-navegador", action="store_true")
    op = a.parse_args()
    if op.video and not Path(op.video).is_file():
        sys.exit(f"No existe el vídeo: {op.video}")

    print("Cargando los modelos, espera unos segundos...")
    import logging

    from werkzeug.serving import make_server

    from ergovista.datos import Datos
    from ergovista.filtros import FILTROS
    from ergovista.motor import Motor
    from ergovista.nucleo import Nucleo
    from ergovista.personas import Personas
    from ergovista.servidor import crear_app
    from ergovista.vision import Vision

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    nucleo = Nucleo(Datos(RAIZ / "datos"), Personas(RAIZ / "datos" / "personas.json"), RAIZ / "datos" / "config.json",
                    filtros=FILTROS)
    motor = Motor(nucleo, Vision(), op.video or op.camara)
    try:
        web = make_server("127.0.0.1", op.puerto, crear_app(motor, op.puerto), threaded=True)
    except (OSError, SystemExit):
        sys.exit(f"El puerto {op.puerto} está ocupado. Prueba: python main.py --puerto 8800")
    web.daemon_threads = True
    threading.Thread(target=web.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{op.puerto}"
    print(f"\n  ErgoVista está en marcha:  {url}\n  Para cerrar: Ctrl + C\n")
    if not op.sin_navegador:
        webbrowser.open(url)
    try:
        motor.bucle()  # en el hilo principal: macOS lo necesita para pedir permiso de cámara
    except KeyboardInterrupt:
        pass
    motor.vivo = False
    with motor.lock:
        try:
            nucleo.accion("terminar")  # guarda el último minuto y los CSV
        except PermissionError:
            print("No pude actualizar los CSV: están abiertos en Excel. Tus datos sí están guardados.")
    print("\n¡Hasta luego!")


if __name__ == "__main__":
    main()
