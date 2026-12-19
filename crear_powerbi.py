"""Crea el panel de Power BI ya montado: tablas, relaciones, medidas DAX y gráficos.

    python crear_powerbi.py --ejemplo   con datos inventados (para ver cómo queda)
    python crear_powerbi.py --real      con tus datos

Solo usa Python, sin instalar nada. Escribe un proyecto .pbip (formato oficial de Microsoft).
"""
import argparse
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ESQUEMA = "https://developer.microsoft.com/json-schemas/fabric/"
TINTA, AGUA, AMBAR, ROJO, GRIS = "#141B34", "#0E8C7F", "#D9822B", "#C8412F", "#5D6785"

# ---------------------------------------------------------------- datos (Power Query)
TIPOS_M = {"dateTime": "type datetime", "string": "type text", "double": "type number", "int64": "Int64.Type"}
MINUTOS = {"momento": "dateTime", "sesion": "string", "presente_s": "double", "distancia_cm": "double",
           "parpadeos": "int64", "ojos_s": "double", "postura_mala_s": "double", "cerca_s": "double",
           "luz": "double", "nota": "int64", "origen": "string", "minuto_sesion": "int64"}
EVENTOS = {"momento": "dateTime", "sesion": "string", "tipo": "string", "clase": "string", "origen": "string"}


def consulta(archivo, columnas, extra):
    tipos = ", ".join(f'{{"{c}", {TIPOS_M[t]}}}' for c, t in columnas.items())
    return [
        "let",
        f'    Origen = Csv.Document(File.Contents(Carpeta & "{archivo}"), [Delimiter = ",", Encoding = 65001]),',
        "    Cabecera = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),",
        f'    Tipos = Table.TransformColumnTypes(Cabecera, {{{tipos}}}, "en-US"),',
        *extra,
        "in", "    Fin",
    ]


M_MINUTOS = consulta("minutos.csv", MINUTOS, [
    '    Fecha = Table.AddColumn(Tipos, "Fecha", each DateTime.Date([momento]), type date),',
    '    Hora = Table.AddColumn(Fecha, "Hora", each Time.Hour([momento]), Int64.Type),',
    '    Fin = Table.AddColumn(Hora, "Minutos sentada", each Number.IntegerDivide([minuto_sesion] - 1, 15) * 15, Int64.Type)',
])
M_EVENTOS = consulta("eventos.csv", EVENTOS, [
    '    Fecha = Table.AddColumn(Tipos, "Fecha", each DateTime.Date([momento]), type date),',
    '    Fin = Table.AddColumn(Fecha, "Hora", each Time.Hour([momento]), Int64.Type)',
])
M_CALENDARIO = [
    "let",
    "    Hoy = DateTime.Date(DateTime.LocalNow()),",
    "    Inicio = List.Min(Minutos[Fecha], Hoy),",
    "    Final = List.Max(Minutos[Fecha], Hoy),",
    "    Lista = List.Dates(Inicio, Duration.Days(Final - Inicio) + 1, #duration(1, 0, 0, 0)),",
    '    Tabla = Table.FromList(Lista, Splitter.SplitByNothing(), type table [Fecha = date]),',
    '    Num = Table.AddColumn(Tabla, "Num", each Date.DayOfWeek([Fecha], Day.Monday) + 1, Int64.Type),',
    '    Fin = Table.AddColumn(Num, "Dia", each {"Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"}{[Num] - 1}, type text)',
    "in", "    Fin",
]

# ---------------------------------------------------------------- medidas DAX
MEDIDAS = {
    "Horas": ("DIVIDE(SUM(Minutos[presente_s]), 3600)", "0.0"),
    "Nota media": ("DIVIDE(SUMX(Minutos, Minutos[nota] * Minutos[presente_s]), SUM(Minutos[presente_s]))", "0"),
    "Distancia media": ("DIVIDE(SUMX(Minutos, Minutos[distancia_cm] * Minutos[presente_s]), SUM(Minutos[presente_s]))", '0 "cm"'),
    "Parpadeos por minuto": ("DIVIDE(SUM(Minutos[parpadeos]), DIVIDE(SUM(Minutos[ojos_s]), 60))", "0.0"),
    "Buena postura": ("1 - DIVIDE(SUM(Minutos[postura_mala_s]), SUM(Minutos[presente_s]))", "0%"),
    "Avisos": ('CALCULATE(COUNTROWS(Eventos), Eventos[clase] = "Aviso")', "0"),
    "Tragos de agua": ('COALESCE(CALCULATE(COUNTROWS(Eventos), Eventos[tipo] = "Agua"), 0)', "0"),
    "Alertas de sueño": ('COALESCE(CALCULATE(COUNTROWS(Eventos), Eventos[tipo] IN {"Ojos cerrados", "Bostezo"}), 0)', "0"),
    "Peticiones de ayuda": ('COALESCE(CALCULATE(COUNTROWS(Eventos), Eventos[tipo] = "Ayuda"), 0)', "0"),
    "Veces cogido": ('CALCULATE(COUNTROWS(Eventos), Eventos[clase] = "Objeto")', "0"),
    "Veces con el móvil": ('COALESCE(CALCULATE(COUNTROWS(Eventos), Eventos[tipo] = "Móvil"), 0)', "0"),
    "Color nota": ('VAR n = [Nota media] RETURN SWITCH(TRUE(), ISBLANK(n), "#FFFFFF", n >= 85, "#A9DDD3", n >= 75, "#DDF0EC", n >= 65, "#FBE3C4", "#F3B8AE")', None),
    "Origen de los datos": ('IF(CALCULATE(COUNTROWS(Minutos), ALL(Minutos), Minutos[origen] = "simulado") > 0, "Datos de ejemplo (simulados)", "Mis datos reales")', None),
}
OCULTAS = {"momento", "sesion", "origen", "minuto_sesion", "Num"}


def columna(nombre, tipo):
    c = {"name": nombre, "dataType": tipo, "sourceColumn": nombre, "summarizeBy": "none",
         "annotations": [{"name": "SummarizationSetBy", "value": "User"}]}
    if nombre in OCULTAS:
        c["isHidden"] = True
    if nombre == "Fecha":
        c["formatString"] = "dd/MM/yyyy"
    if nombre == "Dia":
        c["sortByColumn"] = "Num"
    return c


def tabla(nombre, columnas, m, medidas=None):
    t = {"name": nombre, "columns": [columna(*c) for c in columnas.items()],
         "partitions": [{"name": nombre, "mode": "import", "source": {"type": "m", "expression": m}}]}
    if medidas:
        t["measures"] = [{"name": n, "expression": dax, **({"formatString": f} if f else {})}
                         for n, (dax, f) in medidas.items()]
    return t


def modelo(carpeta):
    ruta = str(carpeta) + os.sep
    return {
        "name": "ErgoVista", "compatibilityLevel": 1567,
        "model": {
            "culture": "es-ES", "sourceQueryCulture": "es-ES",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "expressions": [{
                "name": "Carpeta", "kind": "m",
                "description": "Carpeta donde están los CSV. Cámbiala si mueves el proyecto.",
                "expression": f'"{ruta}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'}],
            "tables": [
                tabla("Minutos", {**MINUTOS, "Fecha": "dateTime", "Hora": "int64", "Minutos sentada": "int64"},
                      M_MINUTOS, MEDIDAS),
                tabla("Eventos", {**EVENTOS, "Fecha": "dateTime", "Hora": "int64"}, M_EVENTOS),
                tabla("Calendario", {"Fecha": "dateTime", "Num": "int64", "Dia": "string"}, M_CALENDARIO),
            ],
            "relationships": [
                {"name": "minutos_calendario", "fromTable": "Minutos", "fromColumn": "Fecha",
                 "toTable": "Calendario", "toColumn": "Fecha"},
                {"name": "eventos_calendario", "fromTable": "Eventos", "fromColumn": "Fecha",
                 "toTable": "Calendario", "toColumn": "Fecha"},
            ],
            "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"}],
        },
    }


# ---------------------------------------------------------------- informe (PBIR)
def lit(v):
    texto = "true" if v is True else "false" if v is False else f"{v}D" if isinstance(v, (int, float)) \
        else "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": texto}}}


def color(c):
    return {"solid": {"color": lit(c)}}


def campo(ref, medida):
    entidad, prop = ref.split(".", 1)
    return {"Measure" if medida else "Column":
            {"Expression": {"SourceRef": {"Entity": entidad}}, "Property": prop}}


def proyeccion(ref, nombre=None):
    entidad, prop = ref.split(".", 1)
    medida = entidad == "Minutos" and prop in MEDIDAS
    p = {"field": campo(ref, medida), "queryRef": ref, "nativeQueryRef": nombre or prop}
    if nombre:
        p["displayName"] = nombre
    if not medida:
        p["active"] = True
    return p


def obj(**props):
    return [{"properties": props}]


def visual(tipo, caja, roles, titulo=None, objetos=None, orden=None):
    x, y, an, al = caja
    consulta_v = {"queryState": {r: {"projections": [proyeccion(*(c if isinstance(c, tuple) else (c,)))
                                                      for c in cs]} for r, cs in roles.items()}}
    if orden:
        ref, sentido = orden
        entidad, prop = ref.split(".", 1)
        consulta_v["sortDefinition"] = {"sort": [{
            "field": campo(ref, entidad == "Minutos" and prop in MEDIDAS), "direction": sentido}]}
    cont = {"title": obj(show=lit(bool(titulo)), **({"text": lit(titulo)} if titulo else {}))}
    v = {"visualType": tipo, "objects": objetos or {}, "visualContainerObjects": cont,
         "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = consulta_v
    return {"position": {"x": x, "y": y, "width": an, "height": al, "z": 0, "tabOrder": 0}, "visual": v}


def texto(caja, frase, tam=24):
    v = visual("textbox", caja, {}, None, {"general": [{"properties": {"paragraphs": [{"textRuns": [
        {"value": frase, "textStyle": {"fontSize": f"{tam}pt", "fontWeight": "bold", "color": TINTA}}]}]}}]})
    v["visual"]["visualContainerObjects"]["background"] = obj(show=lit(False))
    return v


def tarjeta(i, medida, tono=TINTA):
    return visual("card", (24 + i * 206, 84, 196, 104), {"Values": [f"Minutos.{medida}"]}, medida, {
        "labels": obj(color=color(tono), fontSize=lit(28)), "categoryLabels": obj(show=lit(False))})


def grafico(tipo, caja, eje, valor, titulo, tono, orden=None, minimo=None, etiquetas=False):
    eje_y = {"showAxisTitle": lit(False), "show": lit(not etiquetas)}
    if minimo is not None:
        eje_y["start"] = lit(minimo)
    cat = {"showAxisTitle": lit(False)}
    return visual(tipo, caja, {"Category": [eje], "Y": [valor]}, titulo, {
        "dataPoint": obj(defaultColor=color(tono), fill=color(tono)),
        "valueAxis": obj(**eje_y), "categoryAxis": obj(**cat),
        "labels": obj(show=lit(etiquetas)), "legend": obj(show=lit(False)),
    }, orden)


def paginas():
    origen = visual("card", (760, 20, 250, 48), {"Values": ["Minutos.Origen de los datos"]}, None, {
        "labels": obj(color=color(GRIS), fontSize=lit(11)), "categoryLabels": obj(show=lit(False))})
    fechas = visual("slicer", (1026, 12, 230, 66), {"Values": ["Calendario.Fecha"]}, None, {
        "data": obj(mode=lit("Between")), "header": obj(show=lit(False))})
    matriz = visual("pivotTable", (24, 84, 760, 340), {
        "Rows": ["Calendario.Dia"], "Columns": ["Minutos.Hora"], "Values": ["Minutos.Nota media"]},
        "Nota por día y hora: en rojo, cuando peor te sientas", {
        "values": [{"properties": {"backColor": {"solid": {"color": {"expr": campo("Minutos.Color nota", True)}}}},
                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": "Minutos.Nota media"}}],
        "subTotals": obj(rowSubtotals=lit(False), columnSubtotals=lit(False))})
    filtro = visual("clusteredBarChart", (800, 204, 456, 492),
                    {"Category": ["Eventos.tipo"], "Y": ["Minutos.Avisos"]}, "Avisos por motivo", {
                        "dataPoint": obj(defaultColor=color(AMBAR), fill=color(AMBAR)),
                        "valueAxis": obj(show=lit(False)), "categoryAxis": obj(showAxisTitle=lit(False)),
                        "labels": obj(show=lit(True))}, ("Minutos.Avisos", "Descending"))
    return [
        ("resumen", "Resumen", [
            texto((24, 16, 700, 56), "ErgoVista: cómo trabajas"), origen, fechas,
            tarjeta(0, "Nota media", AGUA), tarjeta(1, "Horas"), tarjeta(2, "Buena postura"),
            tarjeta(3, "Distancia media"), tarjeta(4, "Parpadeos por minuto"), tarjeta(5, "Tragos de agua"),
            grafico("lineChart", (24, 204, 760, 238), "Calendario.Fecha", "Minutos.Nota media",
                    "Tu nota cada día", AGUA),
            grafico("clusteredColumnChart", (24, 458, 760, 238), "Calendario.Fecha", "Minutos.Horas",
                    "Horas delante de la pantalla", TINTA),
            filtro]),
        ("cansancio", "Cuándo te cansas", [
            texto((24, 16, 700, 56), "¿Cuándo te cansas?"), origen, fechas, matriz,
            grafico("clusteredColumnChart", (800, 84, 456, 340), "Minutos.Minutos sentada", "Minutos.Nota media",
                    "Nota según los minutos sentada", AGUA, ("Minutos.Minutos sentada", "Ascending")),
            grafico("lineChart", (24, 440, 608, 256), "Minutos.Hora", "Minutos.Distancia media",
                    "Distancia a la pantalla (cm) por hora", TINTA, ("Minutos.Hora", "Ascending")),
            grafico("lineChart", (648, 440, 608, 256), "Minutos.Hora", "Minutos.Parpadeos por minuto",
                    "Parpadeos por minuto, por hora", AMBAR, ("Minutos.Hora", "Ascending"))]),
        ("seguridad", "Sueño y objetos", [
            texto((24, 16, 700, 56), "Sueño y objetos"), origen, fechas,
            tarjeta(0, "Alertas de sueño", ROJO), tarjeta(1, "Peticiones de ayuda"), tarjeta(2, "Veces con el móvil"),
            grafico("clusteredColumnChart", (24, 204, 608, 492), "Eventos.Hora", "Minutos.Alertas de sueño",
                    "Alertas de sueño por hora", ROJO, ("Eventos.Hora", "Ascending")),
            grafico("clusteredBarChart", (648, 204, 608, 492), "Eventos.tipo", "Minutos.Veces cogido",
                    "Objetos que coges", AGUA, ("Minutos.Veces cogido", "Descending"), etiquetas=True)]),
    ]


TEMA = {
    "name": "ErgoVista", "dataColors": [AGUA, AMBAR, TINTA, ROJO, "#6F7FB5", "#8CC5BC"],
    "background": "#FFFFFF", "foreground": TINTA, "tableAccent": AGUA,
    "visualStyles": {
        "*": {"*": {"background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                    "title": [{"fontColor": {"solid": {"color": TINTA}}, "fontSize": 12, "bold": True}]}},
        "page": {"*": {"background": [{"color": {"solid": {"color": "#EEF1F8"}}, "transparency": 0}]}}},
}


def escribir(ruta, dato):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(dato, ensure_ascii=False, indent=2), "utf-8")


def plataforma(tipo):
    return {"$schema": ESQUEMA + "gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": tipo, "displayName": "ErgoVista"},
            "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}}


def crear(carpeta_csv, destino):
    carpeta_csv, destino = Path(carpeta_csv).resolve(), Path(destino)
    if destino.exists():
        shutil.rmtree(destino)
    inf, sem = destino / "ErgoVista.Report", destino / "ErgoVista.SemanticModel"
    escribir(destino / "ErgoVista.pbip", {
        "$schema": ESQUEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": "ErgoVista.Report"}}], "settings": {"enableAutoRecovery": True}})
    escribir(sem / ".platform", plataforma("SemanticModel"))
    escribir(sem / "definition.pbism", {
        "$schema": ESQUEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}})
    escribir(sem / "model.bim", modelo(carpeta_csv))

    escribir(inf / ".platform", plataforma("Report"))
    escribir(inf / "definition.pbir", {
        "$schema": ESQUEMA + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": "../ErgoVista.SemanticModel"}}})
    escribir(inf / "StaticResources/RegisteredResources/ErgoVista.json", TEMA)
    d, base = inf / "definition", ESQUEMA + "item/report/definition/"
    escribir(d / "version.json", {"$schema": base + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    escribir(d / "report.json", {
        "$schema": base + "report/3.0.0/schema.json",
        "themeCollection": {"customTheme": {
            "name": "ErgoVista.json", "type": "RegisteredResources",
            "reportVersionAtImport": {"visual": "2.0.0", "page": "2.0.0", "report": "3.0.0"}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [
            {"name": "ErgoVista.json", "path": "ErgoVista.json", "type": "CustomTheme"}]}]})
    lista = paginas()
    escribir(d / "pages/pages.json", {"$schema": base + "pagesMetadata/1.0.0/schema.json",
                                      "pageOrder": [p[0] for p in lista], "activePageName": lista[0][0]})
    for nombre, titulo, visuales in lista:
        escribir(d / f"pages/{nombre}/page.json", {
            "$schema": base + "page/2.0.0/schema.json", "name": nombre, "displayName": titulo,
            "displayOption": "FitToPage", "width": 1280, "height": 720})
        for i, v in enumerate(visuales):
            v = json.loads(json.dumps(v))
            v["position"].update(z=i * 1000, tabOrder=i * 1000)
            escribir(d / f"pages/{nombre}/visuals/{nombre}{i:02d}/visual.json", {
                "$schema": base + "visualContainer/2.0.0/schema.json", "name": f"{nombre}{i:02d}", **v})
    return destino / "ErgoVista.pbip"


def main():
    a = argparse.ArgumentParser(description="Crea el panel de Power BI")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--ejemplo", action="store_true")
    g.add_argument("--real", action="store_true")
    op = a.parse_args()
    if op.ejemplo:
        import ejemplo
        carpeta = RAIZ / "datos_ejemplo"
        ejemplo.crear(carpeta)
    else:
        from ergovista.datos import Datos
        carpeta = RAIZ / "datos"
        if not (carpeta / "ergovista.db").exists():
            sys.exit("Aún no tienes datos. Usa ErgoVista unos minutos o prueba con --ejemplo.")
        datos = Datos(carpeta)
        try:
            datos.exportar()
        except PermissionError:
            sys.exit("Cierra los CSV en Excel y prueba otra vez.")
        datos.cerrar()
    destino = RAIZ / "PowerBI" / ("ejemplo" if op.ejemplo else "real")
    try:
        archivo = crear(carpeta, destino)
    except PermissionError:
        sys.exit("Cierra Power BI y prueba otra vez.")
    print(f"\nPanel creado: {archivo}\nEn Power BI pulsa Inicio > Actualizar para cargar los datos.")
    if sys.platform == "win32":
        try:
            os.startfile(archivo)
        except OSError:
            print("No se pudo abrir solo. Instala Power BI Desktop y abre el archivo con doble clic.")


if __name__ == "__main__":
    main()
