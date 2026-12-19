"""Página web local. Solo se puede abrir desde tu propio ordenador."""
import json
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from .filtros import DE_BELLEZA, FILTROS

WEB = Path(__file__).resolve().parent / "web"


def crear_app(motor, puerto):
    app = Flask(__name__, static_folder=None)
    permitidos = {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}
    nucleo = motor.nucleo

    @app.before_request
    def solo_local():
        # Evita que otra página abierta en el navegador use tu cámara o dé órdenes.
        origen = request.headers.get("Origin")
        if request.host not in permitidos or (origen and origen.split("://")[-1] not in permitidos):
            abort(403)
        if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and request.path != "/":
            abort(403)
        if request.method == "POST" and not request.is_json:
            abort(415)

    @app.get("/")
    def inicio():
        return send_from_directory(WEB, "index.html")

    @app.get("/web/<path:f>")
    def archivos(f):
        return send_from_directory(WEB, f, max_age=0)

    @app.get("/video")
    def video():
        return Response(motor.fotos(), mimetype="multipart/x-mixed-replace; boundary=foto")

    @app.get("/foto.jpg")
    def foto():
        if motor.jpg is None:
            abort(404)
        nombre = time.strftime("ergovista_%Y%m%d_%H%M%S.jpg")
        return Response(motor.jpg, mimetype="image/jpeg",
                        headers={"Content-Disposition": f"attachment; filename={nombre}"})

    @app.get("/api/filtros")
    def filtros():
        return Response(json.dumps({"nombres": FILTROS, "belleza": DE_BELLEZA}), mimetype="application/json")

    @app.get("/api/eventos")
    def eventos():
        def flujo():
            while motor.vivo:
                yield f"data: {json.dumps(motor.estado())}\n\n"
                time.sleep(0.1)
        return Response(flujo(), mimetype="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/<orden>")
    def ordenar(orden):
        cuerpo = request.get_json()
        if not isinstance(cuerpo, dict):
            abort(400)
        with motor.lock:
            try:
                if orden == "accion":
                    nucleo.accion(cuerpo.get("valor"))
                elif orden == "config":
                    nucleo.cambiar_config(cuerpo)
                elif orden == "filtro":
                    nucleo.elegir_filtro(cuerpo.get("valor"))
                elif orden == "fuerza":
                    nucleo.elegir_fuerza(cuerpo.get("valor"))
                elif orden == "grosor":
                    nucleo.elegir_grosor(cuerpo.get("valor"))
                elif orden == "trazo":
                    nucleo.raton(cuerpo.get("puntos"), cuerpo.get("nuevo") is True)
                elif orden == "color":
                    nucleo.elegir_color(cuerpo.get("valor"))
                elif orden == "tecla":
                    nucleo.pulsar(cuerpo.get("valor"))
                elif orden == "registrar":
                    nucleo.registrar(cuerpo.get("nombre"), cuerpo.get("permiso"), cuerpo)
                elif orden == "borrar_persona":
                    nucleo.personas.borrar(cuerpo.get("valor"))
                elif orden == "exportar":
                    nucleo.datos.exportar()
                else:
                    abort(404)
            except PermissionError:
                return jsonify(error="Cierra los CSV en Excel y prueba otra vez."), 409
            except (TypeError, ValueError):
                abort(400)
        return jsonify(ok=True)

    return app
