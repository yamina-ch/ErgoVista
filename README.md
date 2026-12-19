# ErgoVista

La cámara cuida tu vista, tu espalda y tu atención. Te despierta si te duermes, y Power BI te enseña cuándo estás peor.

**Python · OpenCV · MediaPipe · YOLOv8 (ONNX) · Flask · SQLite · Power BI (DAX y Power Query)**

## 1. Ejecutar la cámara

Necesitas una cámara y Python 3.11 o más nuevo.

- **Windows:** doble clic en `iniciar.bat`
- **Mac (chip Apple) / Linux:** `./iniciar.sh`

La primera vez instala todo y tarda unos minutos. Se abre solo en `http://127.0.0.1:8766`.
Siéntate recta, pulsa **Empezar** y mira la pantalla 4 segundos. Al acabar, pulsa **Terminar**.

## 2. Abrir Power BI (solo Windows)

1. Instala [Power BI Desktop](https://www.microsoft.com/power-platform/products/power-bi/desktop) (gratis).
2. Doble clic en `powerbi.bat`. Elige **1** (datos de ejemplo) o **2** (tus datos).
3. En Power BI pulsa **Inicio > Actualizar**.

Después, para ver datos nuevos: **Terminar** en ErgoVista y **Actualizar** en Power BI.
Si vuelves a usar `powerbi.bat`, el panel se crea de nuevo. Si lo cambias a mano, guárdalo antes como `.pbix` con otro nombre.

## Qué mide

| Medida | Cómo | Avisa si |
|---|---|---|
| Distancia | Posición 3D de la cara | Menos de 45 cm durante 8 s |
| Postura | Altura e inclinación de la cabeza, comparadas con tu postura buena | 15 s mal |
| Parpadeo | Párpados, con dos límites | Menos de 8 por minuto |
| Luz | Brillo de la imagen | Poca luz 30 s |
| Vista | Regla 20-20-20 | 20 min sin mirar lejos 20 s |
| Tiempo sentada | Presencia | 50 min sin levantarte 2 min |
| Agua | YOLOv8: vaso o botella junto a la boca | Cuenta los tragos |

| Sueño | Ojos cerrados y bostezos | 3 s (1,5 s en modo conductor). Mirando abajo en el PC, 8 s |
| Objeto en la mano | YOLOv8s + YOLOE + puntos de la mano | Muestra el nombre (unos 60 tipos de objeto) |

**Nota (0 a 100):** postura 40, distancia 30, parpadeo 20, luz 10. Es una fórmula propia.
Los límites están al principio de `ergovista/salud.py`.

## Gestos

- ✋ 2 segundos: pedir ayuda (aviso de Windows y sonido)
- 👍 1 segundo: cambiar de filtro
- ✌️ 1 segundo: abrir o cerrar la calculadora
- 🤏 en la calculadora: apunta con el índice y junta el pulgar para pulsar
- ☝️ en la pizarra: un dedo pinta; dos dedos o la mano abierta paran
- Con un objeto en la mano (manzana, taza, móvil...): en la pizarra, modo **Con un objeto**. El centro del objeto es el lápiz. Solo pinta mientras mantienes la tecla espacio.

## Calculadora

Dos formas de usarla: el teclado en el aire, o signos con las manos (botón **Usar signos con las manos**):

| Tecla | Signo | Tecla | Signo |
|---|---|---|---|
| + | índice y pulgar en L | = | 👍 |
| − | mano plana tumbada | borrar | 👎 |
| × | mano en forma de C | coma | 👌 |
| ÷ | mano plana en diagonal | 0 | ✊ |
| 1 a 5 | cuenta dedos | 6 a 9 | suma las dos manos |

Mantén cada signo 1 segundo. Los diez dedos cierran la calculadora.
La idea de estos signos es de [CalcCam](https://github.com/Eneeeeed/CalcCam), de Andree Renzo Camavilca Chavez. El código es propio: usa reglas geométricas en lugar de un modelo entrenado.

## Filtros y pizarra

Hay 21. De belleza: belleza, cara fresca, maquillaje natural, nude, bronce, labios rojos, gala, glam, noche y pecas, con barra de intensidad y botón para ver el antes. Divertidos: ojos grandes, cara divertida, brillos, gato, flores, corona, gafas, foto retro, neón, cómic y cara oculta. El maquillaje se calcula con la luz real de la cara. Los dibujos son propios y se crean con código (`filtros.py`).
**Hacer foto** descarga la imagen con el filtro y lo que hayas dibujado.

## Modo conductor

Se activa en **Ajustes**. La alarma es más rápida y solo avisa de: ojos cerrados, bostezos, móvil en la mano y no mirar al frente.

**Es una demostración. No la uses como sistema de seguridad al conducir**: no está certificada y puede fallar con poca luz, gafas de sol o la cara tapada. Pruébala siempre con el coche parado. Si tienes sueño, para y descansa.

## Personas

En **Personas** registras una cara con su nombre. Tiene que estar delante y dar permiso. A los demás los llama "Desconocido".
La ficha enseña solo lo que escribió la persona. El programa no busca datos en internet ni adivina edad, origen o emociones.
**Analizar cara** dibuja los 478 puntos y mide giro, inclinación, ojos, boca y sonrisa.
La identidad sale como "verificada" después de un parpadeo. Es una prueba sencilla: no la uses para abrir puertas ni cuentas.

Se guardan 128 números en `datos/personas.json`, sin fotos, y se pueden borrar. Son datos biométricos: en Europa el RGPD los protege de forma especial. No subas la carpeta `datos` a internet.

## Panel de Power BI

- **Resumen:** nota diaria, horas, postura, distancia, parpadeos, agua y avisos por motivo.
- **¿Cuándo te cansas?:** mapa por día y hora, y nota según los minutos que llevas sentada.
- **Sueño y objetos:** a qué hora te entra sueño, peticiones de ayuda y qué objetos coges.

Modelo: tablas `Minutos` y `Eventos` unidas a `Calendario`, con medidas DAX. Todo se genera en `crear_powerbi.py`.

## Archivos

```
main.py                 arranca la cámara y la web
crear_powerbi.py        crea el panel de Power BI
ejemplo.py              45 días de datos inventados
ergovista/vision.py     cara, manos, objetos y reconocimiento
ergovista/salud.py      reglas y límites
ergovista/fatiga.py     sueño y bostezos
ergovista/gestos.py     gestos, cursor y pinza
ergovista/filtros.py    filtros y malla de la cara
ergovista/seguidor.py   sigue un objeto con flujo óptico para dibujar
ergovista/personas.py   reconocer a personas registradas
ergovista/calculadora.py
ergovista/nucleo.py     une todo y guarda cada minuto
ergovista/datos.py      SQLite y CSV
ergovista/motor.py      bucle de la cámara
ergovista/servidor.py   servidor local (Flask)
ergovista/web/          la página
tests/                  pruebas: pip install pytest && pytest
```

## Si algo falla

- **No encuentro la cámara:** cierra Zoom o Teams. Con dos cámaras: `iniciar.bat --camara 1`
- **Error de DLL en Windows:** instala "Microsoft Visual C++ Redistributable" (x64)
- **Power BI no abre el archivo:** actualízalo. En versiones viejas activa *Opciones > Características en vista previa > Proyecto de Power BI (.pbip)* y *PBIR*.
- **Power BI no encuentra los CSV:** has movido la carpeta. Ejecuta `powerbi.bat` otra vez.
- **Plan B:** en Power BI, *Obtener datos > Texto/CSV* y elige `minutos.csv` y `eventos.csv` de `datos_ejemplo` o `datos`.

## Límites

- No es un producto médico. Los límites son orientativos.
- La distancia es aproximada: parte de los 60 cm que indicas al empezar (se cambia en Ajustes).
- Los datos de ejemplo son inventados y el panel lo dice. No los presentes como reales.

## Privacidad

El vídeo se procesa en tu PC: no se guarda ni se envía. Solo se guardan números por minuto en `datos/`.
MediaPipe sí manda a Google estadísticas de uso y rendimiento, sin imágenes ([aviso](https://goo.gle/mediapipe-privacy)).

## Licencias

- `face_landmarker.task` y `hand_landmarker.task`: Google MediaPipe (Apache 2.0).
- `face_recognition_sface_2021dec.onnx`: OpenCV Zoo (Apache 2.0).
- `objetos_yolov8s.onnx` y `objetos_yoloe.onnx`: Ultralytics (AGPL-3.0). Si publicas o vendes una app con estos modelos, cumple esa licencia o compra la comercial.
