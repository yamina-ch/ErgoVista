import csv
import json
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crear_powerbi
import ejemplo
from ergovista import salud as s
from ergovista.datos import Datos
from ergovista.calculadora import TECLAS, Calculadora
from ergovista.nucleo import CaraVista, Mano, Nucleo, Percepcion
from ergovista.personas import Personas

DT = 0.05
BIEN = s.Cara(z=50, y=10)  # MediaPipe dice 50, en realidad son 60 cm


class Prueba:
    """Un núcleo con un reloj falso que avanza con los fotogramas."""

    def __init__(self, carpeta):
        self.ahora = datetime(2026, 12, 18, 10, 0, 0)
        self.n = Nucleo(Datos(carpeta), Personas(carpeta / "personas.json"), carpeta / "config.json", lambda: self.ahora,
                        filtros=["nada", "gafas", "gato"])
        self.n.hoy = self.n.datos.hoy(self.ahora.date())

    def pasar(self, segundos, cara=BIEN, parpadear=True, dt=DT, **k):
        for i in range(round(segundos / dt)):
            c = cara
            if cara and parpadear and dt == DT and i % 80 in (0, 1, 2):  # uno cada 4 s
                c = s.Cara(**{**cara.__dict__, "parpado": 0.9})
            self.ahora += timedelta(seconds=dt)
            self.n.procesar(Percepcion(c, **k), dt)

    def empezar(self):
        self.n.accion("empezar")
        self.pasar(4.5, parpadear=False)
        assert self.n.fase == "midiendo"
        return self

    def tipos(self):
        return [f[0] for f in self.n.datos._db.execute("SELECT tipo FROM eventos ORDER BY rowid")]


@pytest.fixture
def p(tmp_path):
    return Prueba(tmp_path)


def cara(**k):
    return s.Cara(**{**BIEN.__dict__, **k})


def test_calibra_la_distancia(p):
    p.empezar().pasar(1)
    assert p.n.distancia == pytest.approx(60)
    p.pasar(1, cara(z=25))
    assert p.n.distancia == pytest.approx(30)


def test_sin_cara_no_empieza(p):
    p.n.accion("empezar")
    p.pasar(20, None)
    assert p.n.fase == "calibrando"


def test_muy_cerca_avisa_una_vez(p):
    p.empezar().pasar(6, cara(z=30))
    assert p.tipos() == []
    p.pasar(20, cara(z=30))
    assert p.tipos() == ["Muy cerca"]


@pytest.mark.parametrize("mala,nombre", [({"y": 4}, "encorvada"), ({"inclinacion": 20}, "inclinada")])
def test_postura(p, mala, nombre):
    p.empezar().pasar(20, cara(**mala))
    assert p.n.postura == nombre and p.tipos() == ["Mala postura"]


def test_movimientos_cortos_no_avisan(p):
    p.empezar()
    for _ in range(5):
        p.pasar(6, cara(y=3, z=30))
        p.pasar(3)
    assert p.tipos() == []


def test_aviso_no_se_repite_si_el_dato_sube_y_baja():
    a = s.Alarma(10, 180)
    avisos = sum(a.actualizar(i % 300 < 240, DT) for i in range(int(170 / DT)))  # 12 s mal, 3 s bien
    assert avisos == 1
    assert sum(a.actualizar(True, DT) for _ in range(int(200 / DT))) == 2


def test_parpadeo():
    b = s.Parpadeo()
    for v in [0, 0.9, 0.45, 0.9, 0.1]:  # tiembla, pero es uno
        b.actualizar(v, DT)
    assert b.total == 1
    for v in [0.9] * 40 + [0]:          # ojos cerrados 2 s: no es parpadeo
        b.actualizar(v, DT)
    assert b.total == 1 and b.por_minuto is None


def test_pocos_parpadeos(p):
    p.empezar().pasar(65)
    assert p.n.parpadeo.por_minuto == pytest.approx(15, abs=1)
    p.pasar(60, parpadear=False)
    assert p.tipos() == ["Pocos parpadeos"]


def test_mirar_abajo_no_es_parpadear(p):
    p.empezar().pasar(5, cara(altura=-30, parpado=0.8), parpadear=False)
    p.pasar(1, parpadear=False)
    assert p.n.parpadeo.total == 0


def test_regla_20_20_20(p):
    p.empezar().pasar(20 * 60 + 5)
    assert p.tipos() == ["Descansa la vista"]
    p.pasar(10, cara(giro=50))
    assert p.n.vista > 1200
    p.pasar(12, cara(giro=50))
    assert p.n.vista == 0 and p.tipos()[-1] == "Descanso de vista"


def test_levantarse(p):
    p.empezar().pasar(51 * 60)
    assert "Levántate" in p.tipos()
    p.pasar(60, None)
    assert p.n.sentada > 3000
    p.pasar(65, None)
    assert p.n.sentada == 0 and p.tipos().count("Descanso") == 1


def test_agua_una_vez_por_trago(p):
    p.empezar().pasar(6, None, bebida_en_boca=True)
    p.pasar(5)
    assert p.tipos() == ["Agua"] and p.n.hoy["agua"] == 1
    p.pasar(25)
    p.pasar(2, None, bebida_en_boca=True)
    assert p.tipos() == ["Agua", "Agua"]


def test_guarda_minutos_y_csv(p):
    p.empezar().pasar(180)
    p.pasar(60, None)
    p.n.accion("terminar")
    filas = list(csv.DictReader(open(p.n.datos.carpeta / "minutos.csv", encoding="utf-8")))
    assert sum(float(f["presente_s"]) for f in filas) == pytest.approx(180, abs=5)  # no guarda trozos de menos de 5 s
    assert all(f["nota"] == "100" and f["origen"] == "real" for f in filas)
    assert [int(f["minuto_sesion"]) for f in filas] == list(range(1, len(filas) + 1))
    assert float(filas[1]["distancia_cm"]) == pytest.approx(60)


def test_pausa_no_mide(p):
    p.empezar().pasar(10)
    p.n.accion("pausar")
    p.pasar(60, cara(z=20))
    assert p.tipos() == []


def test_nota():
    assert s.nota(60, 0, 0, False, 50) == 100
    assert s.nota(60, 60, 60, True, 5) == 0
    assert s.nota(60, 30, 0, False, 50) == 80


def test_config_mala(p):
    p.n.cambiar_config({"distancia_cm": 999, "voz": "si"})
    assert p.n.config == {"distancia_cm": 120, "voz": True, "conductor": False}


def test_ejemplo_marcado_como_simulado(tmp_path):
    ejemplo.crear(tmp_path, dias=10)
    filas = list(csv.DictReader(open(tmp_path / "minutos.csv", encoding="utf-8")))
    assert len(filas) > 500 and {f["origen"] for f in filas} == {"simulado"}


def test_powerbi_usa_columnas_que_existen(tmp_path):
    ejemplo.crear(tmp_path / "csv", dias=3)
    crear_powerbi.crear(tmp_path / "csv", tmp_path / "pbi")
    for nombre, columnas in (("minutos", crear_powerbi.MINUTOS), ("eventos", crear_powerbi.EVENTOS)):
        with open(tmp_path / "csv" / f"{nombre}.csv", encoding="utf-8") as f:
            assert next(csv.reader(f)) == list(columnas)
    m = json.loads((tmp_path / "pbi/ErgoVista.SemanticModel/model.bim").read_text("utf-8"))["model"]
    campos = {f"{t['name']}.{x['name']}" for t in m["tables"] for x in t["columns"] + t.get("measures", [])}
    for t in m["tables"]:  # Power BI no distingue mayúsculas: "nota" y "Nota" chocan
        nombres = [x["name"].lower() for x in t["columns"] + t.get("measures", [])]
        assert len(nombres) == len(set(nombres))
    visuales = list((tmp_path / "pbi").rglob("visual.json"))
    assert len(visuales) == 27
    for v in visuales:
        q = json.loads(v.read_text("utf-8"))["visual"].get("query", {"queryState": {}})
        for rol in q["queryState"].values():
            assert {x["queryRef"] for x in rol["projections"]} <= campos


def test_web_solo_local(p):
    from ergovista.servidor import crear_app
    c = crear_app(SimpleNamespace(nucleo=p.n, lock=threading.RLock(), vivo=True), 8766).test_client()
    url = "http://127.0.0.1:8766"
    assert c.get("/", base_url=url).status_code == 200
    assert c.get("/", base_url="http://malo.com").status_code == 403
    assert c.post("/api/accion", base_url=url, json={"valor": "empezar"}, headers={"Origin": "http://malo.com"}).status_code == 403
    assert c.post("/api/accion", base_url=url, json={"valor": "empezar"}).status_code == 200
    assert c.post("/api/config", base_url=url, json={"distancia_cm": "x"}).status_code == 400


# ---------- sueño ----------
def cerrados(**k):
    return cara(parpado=0.9, **k)


def test_ojos_cerrados_alarma_y_para_al_abrir(p):
    p.empezar().pasar(2.5, cerrados(), parpadear=False)
    assert not p.n.estado()["alarma"]
    p.pasar(1, cerrados(), parpadear=False)
    assert p.n.estado()["alarma"] and p.tipos() == ["Ojos cerrados"]
    assert p.n.avisos[-1]["sistema"]
    p.pasar(10, cerrados(), parpadear=False)
    assert p.tipos() == ["Ojos cerrados"]
    p.pasar(0.7, parpadear=False)
    assert not p.n.estado()["alarma"]


def test_conductor_mas_rapido_y_cabeza_caida(p):
    p.n.cambiar_config({"conductor": True})
    p.empezar().pasar(1.7, cerrados(altura=-40), parpadear=False)
    assert p.tipos() == ["Ojos cerrados"]
    p.pasar(5, None)  # la cabeza cae y no se ve: la alarma sigue
    assert p.n.estado()["alarma"]


def test_mirar_el_teclado_no_es_dormirse(p):
    p.empezar().pasar(6, cerrados(altura=-30), parpadear=False)
    assert p.tipos() == []


def test_parpadear_normal_no_da_sueno(p):
    p.empezar().pasar(120)
    assert p.n.fatiga.nivel == "despierta" and p.tipos() == []


def test_bostezo(p):
    p.empezar()
    for _ in range(10):  # hablar
        p.pasar(0.4, cara(boca=0.7))
        p.pasar(0.4)
    assert p.tipos() == []
    p.pasar(3, cara(boca=0.8))
    assert p.tipos() == ["Bostezo"]


def test_conductor_solo_seguridad(p):
    p.n.cambiar_config({"conductor": True})
    p.empezar().pasar(30, cara(y=0, z=20))
    assert p.tipos() == []
    p.pasar(4, cara(giro=50))
    assert p.tipos() == ["No miras al frente"]
    p.pasar(3, en_mano=["Móvil"])
    assert "Móvil al conducir" in p.tipos()


# ---------- manos ----------
def mano(pul, ind, med, anu, men, angulo=0.0):
    """Mano inventada: cada dedo abierto o cerrado."""
    p = np.zeros((21, 2))
    p[0] = (0, 0)
    for i, (abierto, x) in enumerate(zip((ind, med, anu, men), (-0.3, -0.1, 0.1, 0.3))):
        b = 5 + 4 * i
        p[b], p[b + 1] = (x, -1), (x, -1.4)
        p[b + 2], p[b + 3] = ((x, -1.7), (x, -2.0)) if abierto else ((x, -1.2), (x, -0.9))
    p[1], p[2] = (-0.3, -0.2), (-0.5, -0.5)
    if pul == "arriba":
        # puño de lado: nudillos apilados y pulgar hacia arriba
        p[0] = (0, 0)
        for i in range(4):
            y, b = -0.3 + 0.22 * i, 5 + 4 * i
            p[b:b + 4] = [(0.9, y), (1.3, y), (1.1, y + 0.05), (0.85, y + 0.05)]
        p[1:5] = [(0.3, -0.25), (0.6, -0.5), (0.65, -0.85), (0.66, -1.2)]
    else:
        p[3], p[4] = ((-0.8, -0.75), (-1.1, -1.0)) if pul else ((-0.4, -0.75), (-0.15, -0.85))
    a = np.radians(angulo)
    return p @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) * 0.1 + 0.5


PALMA, PUNO = mano(1, 1, 1, 1, 1), mano(0, 0, 0, 0, 0)
VICTORIA = mano(0, 1, 1, 0, 0)


def test_pedir_ayuda(p):
    p.pasar(1.5, manos=[Mano(PALMA)])
    assert p.tipos() == []
    p.pasar(3, manos=[Mano(PALMA)])
    assert p.tipos() == ["Ayuda"] and p.n.avisos[-1]["sistema"]
    p.pasar(3, manos=[Mano(PALMA)], en_mano=["Libro"])
    assert p.tipos() == ["Ayuda"]


def test_objeto_en_la_mano(p):
    p.empezar().pasar(0.5, en_mano=["Manzana"])
    assert p.n.en_mano == []
    for _ in range(5):
        p.pasar(2, en_mano=["Manzana"])
        p.pasar(1)  # YOLO la pierde un momento
    assert p.n.en_mano == ["Manzana"] and p.tipos() == ["Manzana"]
    p.pasar(3)
    assert p.n.en_mano == []


def test_calcular_en_el_aire(p):
    p.pasar(1.2, manos=[Mano(VICTORIA)])
    assert p.n.calc_abierta
    p.pasar(0.5)
    abierta, cerrada = mano(1, 1, 0, 0, 0), mano(1, 1, 0, 0, 0)
    cerrada[4] = cerrada[8] + 0.001
    x0, y0, an, al = p.n.zona_teclado()
    for t in "12×3=":
        fil = next(i for i, f in enumerate(TECLAS) if t in f)
        xy = (x0 + an * (TECLAS[fil].index(t) + 0.5) / 4, y0 + al * (fil + 0.5) / 5)
        p.pasar(0.75, manos=[Mano(abierta, xy)])
        p.pasar(0.2, manos=[Mano(cerrada, (xy[0] + 0.03, xy[1] + 0.05))])
    assert p.n.calc.texto == "36"
    assert p.tipos() == []


@pytest.mark.parametrize("teclas,bien", [("2+3×4=", "14"), ("0,1+0,2=", "0,3"), ("2×−3=", "−6"), ("7÷2=", "3,5")])
def test_calculadora(teclas, bien):
    c = Calculadora()
    for t in teclas:
        c.pulsar(t)
    assert c.texto == bien


# ---------- personas ----------
def huella(semilla, ruido=0.0):
    base = np.random.default_rng(semilla).normal(size=128)
    return base + ruido * np.random.default_rng(semilla + 99).normal(size=128)


def test_registra_y_reconoce(p, tmp_path):
    p.n.registrar("  Rimina ", True)
    p.pasar(1, caras=[CaraVista(0.5, 0.3, huella(1)), CaraVista(0.8, 0.3, huella(2))])
    assert p.n.personas.caras == {}  # con dos personas delante no registra
    p.pasar(1, caras=[CaraVista(0.5, 0.3, huella(1))])
    assert list(p.n.personas.caras) == ["Rimina"]
    p.pasar(DT, caras=[CaraVista(0.5, 0.3, huella(1, 0.4)), CaraVista(0.8, 0.3, huella(2))])
    assert [v["nombre"] for v in p.n.vistas] == ["Rimina", "Desconocido"]
    p.pasar(DT, caras=[CaraVista(0.52, 0.3)])
    assert p.n.vistas[0]["nombre"] == "Rimina"
    assert list(Personas(tmp_path / "personas.json").caras) == ["Rimina"]
    p.n.personas.borrar("Rimina")
    assert Personas(tmp_path / "personas.json").caras == {}


@pytest.mark.parametrize("nombre,permiso", [("Ana", False), ("", True), ("Ana", "si"), ("Desconocido", True)])
def test_sin_permiso_no_registra(p, nombre, permiso):
    with pytest.raises(ValueError):
        p.n.registrar(nombre, permiso)


def test_ficha_y_prueba_de_vida(p, tmp_path):
    p.n.registrar("Rimina", True, {"ocupacion": "Estudiante", "otra": "x"})
    c = [CaraVista(0.5, 0.3, huella(1))]
    p.pasar(1, parpadear=False, caras=c)
    f = p.n.ficha()
    assert f["nombre"] == "Rimina" and f["ocupacion"] == "Estudiante" and not f["verificada"]
    p.pasar(5, caras=c)  # parpadea
    assert p.n.ficha()["verificada"]
    p.pasar(DT, caras=[CaraVista(0.5, 0.3, huella(2))])
    assert p.n.ficha() == {"nombre": "Desconocido", "parecido": 0, "verificada": False}
    assert Personas(tmp_path / "personas.json").fichas["Rimina"]["ocupacion"] == "Estudiante"


def test_lee_personas_de_la_version_anterior(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps({"Ana": list(huella(3))}), "utf-8")
    assert Personas(tmp_path / "x.json").buscar(huella(3)) == ("Ana", 100)


def test_pulgar_cambia_filtro(p):
    pulgar = mano("arriba", 0, 0, 0, 0)
    for esperado in ("gafas", "gato", "nada"):
        p.pasar(1.2, manos=[Mano(pulgar)])
        assert p.n.filtro == esperado
        p.pasar(0.5)
    p.n.elegir_filtro("gato")
    p.n.cambiar_config({"conductor": True})
    assert p.n.filtro == "nada"


UN_DEDO = mano(0, 1, 0, 0, 0)


def test_pizarra_un_dedo_pinta_dos_paran(p):
    p.n.accion("pizarra")

    def mover(forma, desde, hasta, y=0.2, pasos=20):
        for x in np.linspace(desde, hasta, pasos):
            p.pasar(DT, manos=[Mano(forma, (x, y))])

    mover(PALMA, 0.1, 0.2)
    mover(VICTORIA, 0.2, 0.2)
    assert p.n.trazos == []
    mover(UN_DEDO, 0.2, 0.6)
    assert len(p.n.trazos) == 1 and p.n.estado()["pizarra"]["pinta"]
    mover(VICTORIA, 0.6, 0.9, 0.5, 60)  # 3 s con dos dedos: ni pinta ni abre la calculadora
    assert not p.n.estado()["pizarra"]["pinta"] and not p.n.calc_abierta
    assert all(y < 0.25 for _, y in p.n.trazos[0][1])  # el gesto de parar no deja cola
    mover(UN_DEDO, 0.9, 0.5, 0.5)
    for forma in (PUNO, PALMA):
        mover(forma, 0.5, 0.1, 0.8, 60)
        assert len(p.n.trazos) == 2 and not p.n.estado()["pizarra"]["pinta"]
    assert p.tipos() == []  # la mano abierta aquí no pide ayuda
    p.n.accion("deshacer")
    assert len(p.n.trazos) == 1
    json.dumps(p.n.estado())


def test_pizarra_no_se_corta_por_un_fallo_corto(p):
    p.n.accion("pizarra")
    for i, x in enumerate(np.linspace(0.2, 0.8, 60)):
        p.pasar(DT, manos=[] if i in (20, 21, 40) else [Mano(UN_DEDO, (x, 0.3))])
    assert len(p.n.trazos) == 1
    p.pasar(0.5)
    assert not p.n.estado()["pizarra"]["pinta"]


def test_objeto_cerca_de_la_mano():
    from ergovista.vision import cogido
    m = np.array([[0.4, 0.5], [0.5, 0.7]])
    assert cogido((0.45, 0.3, 0.5, 0.49), [m])        # justo encima de los dedos
    assert not cogido((0.8, 0.3, 0.9, 0.5), [m])
    assert not cogido((0.0, 0.0, 1.0, 0.9), [m])      # demasiado grande
    assert not cogido((0.45, 0.3, 0.5, 0.49), [])


def test_filtros_no_fallan_en_los_bordes():
    from ergovista import filtros
    cara = np.random.default_rng(0).uniform(0, 200, (478, 2))
    for nombre in filtros.FILTROS:
        for mover in (-250, -100, 0, 250, 600):
            img = np.full((300, 400, 3), 120, np.uint8)
            filtros.aplicar(img, nombre, [cara + mover])
            filtros.aplicar(img, nombre, [])


# ---------- calculadora con signos ----------
from ergovista import gestos as g  # noqa: E402


def ce():
    p = mano(1, 1, 1, 1, 1) * 10 - 5
    for i, x in enumerate((-0.15, -0.05, 0.05, 0.15)):
        b = 5 + 4 * i
        p[b:b + 4] = [(x, -1), (x - 0.12, -1.4), (x - 0.4, -1.62), (x - 0.72, -1.6)]
    p[1:5] = [(-0.3, -0.2), (-0.5, -0.45), (-0.75, -0.55), (-1.0, -0.6)]
    return p


def ok_mano():
    p = mano(1, 0, 1, 1, 1)
    p[4] = p[8]
    return p


def plana(grados):
    p = mano(0, 1, 1, 1, 1)
    for b in range(5, 21):
        p[b, 0] = 0.5 + (p[b, 0] - 0.5) * 0.5
    a = np.radians(grados)
    return (p - 0.5) @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])


ABAJO = mano("arriba", 0, 0, 0, 0) * [1, -1]
ELE = mano(1, 1, 0, 0, 0)


@pytest.mark.parametrize("puntos,tecla", [
    (ELE, "+"), (plana(90), "−"), (plana(62), "÷"), (ce(), "×"), (mano("arriba", 0, 0, 0, 0), "="),
    (ABAJO, "⌫"), (ok_mano(), ","), (PUNO, "0"), (mano(0, 1, 0, 0, 0), "1"), (VICTORIA, "2"),
    (mano(0, 1, 1, 1, 0), "3"), (mano(1, 1, 1, 0, 0), "3"), (mano(0, 1, 1, 1, 1), "4"), (PALMA, "5"),
])
def test_signos(puntos, tecla):
    for variante in (puntos, puntos * [-1, 1], puntos * 0.4):
        assert g.tecla_de_mano(variante) == tecla


def test_calcular_con_signos(p):
    p.n.accion("calculadora")
    p.n.accion("modo_calc")

    def hacer(*manos):
        p.pasar(1.3, manos=[Mano(m) for m in manos])
        p.pasar(0.4)

    tres = mano(0, 1, 1, 1, 0)
    for m in [(PALMA, tres), (ELE,), (VICTORIA,), (VICTORIA,), (ABAJO,), (ce(),), (tres,)]:
        hacer(*m)
    assert p.n.calc.texto == "8+2×3"
    hacer(mano("arriba", 0, 0, 0, 0))
    assert p.n.calc.texto == "14" and p.n.filtro == "nada"
    hacer(PALMA, PALMA)
    assert not p.n.calc_abierta and p.tipos() == []
    json.dumps(p.n.estado())


def test_intensidad_de_belleza(p):
    from ergovista import filtros
    cara = np.random.default_rng(0).uniform(60, 240, (478, 2))
    img = np.random.default_rng(1).integers(60, 200, (300, 400, 3), np.uint8)
    for nombre in filtros.DE_BELLEZA:
        assert nombre in filtros.FILTROS
        cero, todo = img.copy(), img.copy()
        filtros.aplicar(cero, nombre, [cara], 0, 0.0)
        filtros.aplicar(todo, nombre, [cara], 0, 1.0)
        assert (cero == img).all() and (todo != img).any()
    p.n.elegir_fuerza(250)
    assert p.n.fuerza == 1
    p.n.elegir_fuerza(40)
    assert p.n.estado()["fuerza"] == 40


# ---------- dibujar con un objeto ----------
def dibujar_con(p, puntos, nombre="Manzana"):
    for x, y in puntos:
        p.pasar(DT, pincel=(x, y, nombre))


def test_objeto_solo_pinta_mientras_aprietas(p):
    p.n.accion("pizarra")
    p.n.accion("pizarra_objeto")
    dibujar_con(p, [(x, 0.5) for x in np.linspace(0.1, 0.2, 40)])
    assert p.n.trazos == []  # sin apretar nunca pinta
    p.n.accion("pintar_si")
    dibujar_con(p, [(x, 0.5) for x in np.linspace(0.2, 0.7, 40)])
    assert len(p.n.trazos) == 1 and p.n.trazos[0][1][-1][0] > 0.65
    p.n.accion("pintar_no")
    dibujar_con(p, [(x, 0.5) for x in np.linspace(0.7, 0.3, 60)])
    assert len(p.n.trazos) == 1 and not p.n.estado()["pizarra"]["pinta"]
    p.n.accion("pintar_si")
    dibujar_con(p, [(0.3, y) for y in np.linspace(0.5, 0.8, 30)])
    assert len(p.n.trazos) == 2
    p.pasar(0.2)
    assert p.n.pincel is None
    p.n.accion("pizarra")
    assert not p.n.lapiz
    json.dumps(p.n.estado())


def test_dibujar_con_raton(p):
    p.n.raton([[0.1, 0.1]], True)
    assert p.n.trazos == []  # pizarra cerrada
    p.n.accion("pizarra")
    p.n.raton([[0.1, 0.1], [0.2, 5]], True)
    p.n.raton([[0.3, 0.3]], False)
    p.n.raton([[0.5, 0.5], [0.6, 0.6]], True)
    assert [len(t[1]) for t in p.n.trazos] == [3, 2] and p.n.trazos[0][1][1] == (0.2, 1.0)


def test_seguidor_compensa_el_retraso_de_yolo():
    import cv2
    from ergovista.seguidor import Seguidor
    azar = np.random.default_rng(3)
    fondo = cv2.GaussianBlur(azar.integers(0, 255, (270, 480), np.uint8), (9, 9), 0)
    cosa = cv2.GaussianBlur(azar.integers(0, 255, (70, 70), np.uint8), (5, 5), 0)
    s, pendiente, errores = Seguidor(), None, []
    for i in range(150):
        t = i / 30
        x, y = int(220 + 130 * np.cos(1.5 * t)), int(120 + 70 * np.sin(1.5 * t))
        img = fondo.copy()
        img[y - 35:y + 35, x - 35:x + 35] = cosa
        s.mover(img, 1 / 30)
        if pendiente and i - pendiente[0] >= 5:  # YOLO contesta 5 fotogramas tarde
            s.corregir([("Manzana", pendiente[1], 0.9, True)], pendiente[2])
            pendiente = None
        if i % 11 == 0:
            caja = ((x - 35) / 480, (y - 35) / 270, (x + 35) / 480, (y + 35) / 270)
            pendiente = (i, caja, s.recorrido.copy())
        if i > 25:
            errores.append(np.hypot(s.centro[0] * 480 - x, s.centro[1] * 270 - y))
    assert np.mean(errores) < 5
    for _ in range(150):
        s.mover(fondo, 1 / 30)
    assert s.centro is None


def test_seguidor_no_usa_lo_que_llevas_puesto():
    from ergovista.seguidor import Seguidor
    s = Seguidor()
    s.corregir([("Gorro", (0.4, 0.1, 0.6, 0.2), 0.9, True), ("Taza o vaso", (0.1, 0.1, 0.2, 0.2), 0.9, False)], s.recorrido)
    assert s.centro is None  # la taza está quieta en la mesa
    s.corregir([("Taza o vaso", (0.3, 0.1, 0.4, 0.2), 0.9, False)], s.recorrido)
    assert s.nombre == "Taza o vaso"
