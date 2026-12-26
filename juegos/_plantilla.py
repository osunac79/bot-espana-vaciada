"""PLANTILLA PARA UN JUEGO NUEVO.

1. Copia este archivo con otro nombre (sin "_" delante), p. ej. juegos/pueblo_fantasma.py
2. Cambia `id` y `nombre`, y rellena las tres partes marcadas con TODO.
3. Listo: el bot lo detecta solo y lo mete en la rotación.
   (Para probarlo sin publicar nada:  python bot.py --simulacro)
"""
from .base import Juego, fecha_limite, letra_elegida


class MiJuego(Juego):
    id = "mi_juego"            # TODO: nombre corto, sin espacios ni tildes
    nombre = "Mi juego"        # TODO: nombre bonito

    def disponible(self, ctx):
        # Devuelve False si faltan datos; el bot se saltará el juego.
        return True

    def nueva_partida(self, ctx):
        # TODO: elige un dato (ctx.carpeta_datos tiene los ficheros de datos)
        # y escribe la pregunta. Máximo ~400 caracteres.
        texto = (
            "🧩 MI JUEGO · España vaciada\n\n"
            "¿Cuánto es 2 + 2?\n\n"
            "A) 3\nB) 4\n\n"
            "Responde A o B 👇\n"
            f"⏳ Hasta el {fecha_limite(ctx)} o hasta que alguien acierte"
        )
        return {"texto": texto, "datos": {"correcta": "b"}}

    def comprobar(self, partida, texto):
        # TODO: decide si la respuesta es correcta.
        letra = letra_elegida(texto, "ab")
        if letra is None:
            return "ignorar"
        return "correcta" if letra == partida["datos"]["correcta"] else "incorrecta"

    def solucion(self, partida):
        # TODO: la solución y un dato curioso, con la fuente.
        return "La respuesta era la B: 4.\n📌 Fuente: INE."

    # OPCIONAL: explicación larga que se publica como respuesta a la solución.
    # Si no la quieres, borra este método. `componer` da el formato y comprueba el largo.
    def explicacion(self, partida, carpeta_datos, limite=1500):
        from .explicaciones import componer
        return componer(
            significa="Qué significa el dato, con cifras.",
            por_que="Causas y matices, citando la fuente.",
            concepto_id="padron",            # id de datos/conceptos.json (o "" para ninguno)
            enlace="https://www.ine.es/",
            carpeta_datos=carpeta_datos,
            limite=limite,
        )
