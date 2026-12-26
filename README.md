# Bot "España vaciada" para Mastodon

Un bot que publica juegos con datos abiertos del INE sobre la España vaciada.
Los juegos **rotan**: cada uno dura **hasta 7 días o hasta que alguien acierte**,
y después sale el siguiente. Se aloja en GitHub y funciona solo (sin Raspberry Pi).

## Qué incluye

| Juego | Qué hace | ¿Funciona ya? |
|---|---|---|
| 🕵️ **Verdad o trola** | Tres frases con datos del INE; una es falsa | Sí: trae 8 preguntas con datos comprobados |
| ⚖️ **¿Más o menos?** | Dos pueblos de menos de 5.000 habitantes: ¿cuál tiene más? | Cuando descargues los datos municipales (paso 6) |

Si un juego no tiene datos, el bot se lo salta y juega con los demás.

## Cómo juega la gente

- Responden **mencionando al bot** o **respondiendo al toot** con su elección: `B`, `la C`, o el nombre del pueblo.
- Cada persona tiene **un intento** por juego (si no, con tres opciones se acierta a base de probar).
- El primer acierto cierra el juego: el bot publica la **solución** (corta, con la fuente) y, **debajo, una respuesta con la explicación** para entender el problema de la España vaciada.
- Cada acierto da **10 puntos**. Quien mencione al bot escribiendo `ranking` recibe la clasificación del mes.
- Los fallos se contestan en modo "no listado" para no llenar las líneas de tiempo.
- El juego nuevo sale **al día siguiente** de cerrarse, a partir de las 10:00 (hora de Madrid).

## La explicación que sale tras cada solución

Es un toot largo (unos 800-1.000 caracteres; el máximo se ajusta) con este formato fijo:

```
📖 PARA ENTENDERLO    qué significa el dato
🔎 ¿POR QUÉ PASA?     causas y matices
💡 CONCEPTO           una definición del glosario (Padrón, saldo migratorio...)
🧭 Compruébalo tú     enlace a la fuente oficial
```

- En **"Verdad o trola"** las explicaciones están escritas a mano, con cifras comprobadas, dentro de `datos/verdad_o_trola.json`.
- En **"¿Más o menos?"** se generan con los datos del pueblo (por ejemplo, "tenía 240 habitantes en 2000 y tiene 120") y rota el concepto del glosario.
- Se publica también cuando se acaba el tiempo sin acierto.
- Si la publicación falla a mitad, el bot guarda la explicación y la reintenta en la vuelta siguiente, sin repetir la solución.
- El glosario está en `datos/conceptos.json`: añade ahí definiciones y cualquier juego puede usarlas.

## Puesta en marcha (una sola vez)

1. **Crea el repositorio** en GitHub (público) y sube todo el contenido de esta carpeta.
2. **Crea la aplicación en Mastodon:** Preferencias → Desarrollo → Nueva aplicación.
   Permisos necesarios: `read:accounts`, `read:notifications`, `write:statuses`.
   Copia el **token de acceso** (el que pone "Tu token de acceso").
3. En el perfil del bot marca **"Esta cuenta es un bot"** (Preferencias → Perfil).
4. **Guarda los secretos** en GitHub: Settings → Secrets and variables → Actions → New repository secret.
   - `MASTODON_URL` → por ejemplo `https://mastodon.social`
   - `MASTODON_TOKEN` → el token del paso 2
   (Nunca escribas el token dentro de ningún archivo.)
5. **Actívalo:** pestaña Actions → "Bot España vaciada" → Run workflow. A partir de ahí se ejecuta solo cada 15 minutos.
6. **Activa "¿Más o menos?"**: Actions → "Actualizar datos del INE" → Run workflow.
   Si falla, abre el registro de esa ejecución, copia el texto y envíamelo (ver "Lo que no he podido comprobar").

## Probarlo sin publicar nada

En tu ordenador, con Python 3.10 o superior:

```
pip install -r requirements.txt
python bot.py --simulacro                          # enseña el primer juego
python bot.py --simulacro --responder "ana: B"     # simula que ana responde B
python bot.py --simulacro --avanzar-dias 8         # adelanta el reloj 8 días
python -m unittest discover -s tests               # pruebas automáticas
```

El simulacro usa su propio `estado_simulacro.json` y nunca toca Mastodon.
Para empezar de cero, borra ese archivo.

## Añadir un juego nuevo (3 pasos)

1. Copia `juegos/_plantilla.py` como `juegos/mi_juego.py`.
2. Cambia `id`, `nombre` y rellena las partes marcadas `TODO`: crear la pregunta, comprobar la respuesta y dar la solución. Opcional: añade `explicacion(...)` para que tu juego también publique su explicación larga (mira cómo lo hace `juegos/verdad_o_trola.py`).
3. Súbelo a GitHub. **No hay que tocar nada más**: el bot lo detecta y lo mete en la rotación.

Para desactivar un juego sin borrarlo, añade su `id` a `juegos_desactivados` en `ajustes.json`.

## Añadir preguntas a "Verdad o trola"

Edita `datos/verdad_o_trola.json`: copia un bloque, cambia el `id` y los textos
(2 frases verdaderas, 1 falsa, la corrección y la fuente). Frases de unos 90 caracteres.
Cada pregunta lleva su `explicacion`: `significa`, `por_que`, un `concepto` (id del glosario) y un `enlace`.
Cuando se acaban las preguntas, el bot empieza otra vuelta. Con 8 preguntas y dos juegos rotando, dan para unos 4 meses; conviene ir añadiendo.

## Ajustes (`ajustes.json`)

| Ajuste | Qué hace |
|---|---|
| `hora_publicacion` | Hora a partir de la cual sale el juego nuevo (10 = 10:00) |
| `dias_maximos` | Días máximos de cada juego (7) |
| `puntos_por_acierto` | Puntos por acertar (10) |
| `ranking` | `false` desactiva puntos y clasificación |
| `hashtags` | Hashtags que se añaden a cada toot |
| `juegos_desactivados` | Lista de ids de juegos apagados |
| `limite_caracteres` | 2000, el máximo de tu instancia (si fuera otro, cámbialo; las preguntas y soluciones siguen siendo cortas) |
| `largo_maximo_explicacion` | 1500: largo máximo de la explicación (un enlace cuenta como 23 caracteres) |

## Cómo está organizado

```
bot.py              motor: rotación, corrección, puntos, publicación
cliente.py          conexión con Mastodon (y un Mastodon de mentira para pruebas)
almacen.py          guarda el estado y el ranking en estado.json
actualizar_datos.py descarga la población municipal del INE
ajustes.json        configuración
juegos/             un archivo por juego (y explicaciones.py, el formato de las explicaciones)
datos/              datos de los juegos y glosario (conceptos.json)
tests/              pruebas automáticas
.github/workflows/  las tareas programadas de GitHub
```

## Lo que no he podido comprobar

Se ha probado con un Mastodon simulado (27 pruebas automáticas y un simulacro de varios días),
pero estas dos cosas no se han podido verificar contra los servicios reales:

- **La descarga del INE** (`actualizar_datos.py`): el número de tabla (`2915`) y el formato de los nombres están escritos de memoria. Si el INE los devuelve distinto, el programa lo avisa y enseña lo que recibe para ajustarlo.
- **La evolución de cada pueblo** (columnas `hab_2000` y `hab_2018`): depende de que la tabla del INE traiga series anuales. Si no las trae, la explicación de "¿Más o menos?" sale igualmente, solo que sin la frase de evolución.
- **La conexión real con Mastodon** (`cliente.py`): sigue la API oficial, pero conviene hacer una primera prueba con `workflow_dispatch` y mirar el registro.

Los datos de "Verdad o trola" y sus explicaciones proceden de notas del INE, del MITECO y del MAPA (con cifras del Padrón); las fuentes están en cada pregunta.
