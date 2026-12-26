"""Base común de todos los juegos.

Un juego nuevo es una clase que hereda de `Juego` y rellena estas partes:
  - id, nombre
  - disponible(ctx)      -> ¿se puede jugar ahora? (por ejemplo, si existen sus datos)
  - nueva_partida(ctx)   -> crea la pregunta
  - comprobar(...)       -> dice si una respuesta es correcta
  - solucion(...)        -> texto con la solución y el dato curioso

El motor (bot.py) se ocupa del resto: publicar, rotar, contar días, puntos...
"""
import random
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


@dataclass
class Contexto:
    """Lo que el motor le da a cada juego."""
    ahora: datetime          # fecha y hora actual (zona horaria de España)
    rng: random.Random       # azar (para poder repetir partidas en las pruebas)
    carpeta_datos: Path      # carpeta "datos/"
    memoria: dict            # espacio propio del juego; se guarda entre partidas
    ajustes: dict            # contenido de ajustes.json


class Juego:
    id = ""                  # nombre corto sin espacios, p. ej. "mas_o_menos"
    nombre = ""              # nombre bonito, p. ej. "¿Más o menos?"
    intentos_por_jugador = 1  # cuántas veces puede responder cada persona

    def disponible(self, ctx):
        return True

    def nueva_partida(self, ctx):
        """Devuelve {"texto": "toot de la pregunta", "datos": {...}}.

        "datos" se guarda y se le devuelve al juego en comprobar() y solucion().
        No incluyas los hashtags: los añade el motor.
        """
        raise NotImplementedError

    def comprobar(self, partida, texto):
        """Devuelve "correcta", "incorrecta" o "ignorar" (si no es un intento de respuesta)."""
        raise NotImplementedError

    def solucion(self, partida):
        """Texto con la solución (sin cabecera ni hashtags: los pone el motor)."""
        raise NotImplementedError

    def explicacion(self, partida, carpeta_datos, limite=1500):
        """OPCIONAL. Texto largo e instructivo que se publica como respuesta a la solución.

        Devuelve None si el juego no tiene explicación. Mira juegos/explicaciones.py:
        ahí hay una función `componer(..., limite=limite)` que da el formato (📖 🔎 💡 🧭)
        y se asegura de que cabe.
        """
        return None


# ---------- utilidades para los juegos ----------

def normalizar(texto):
    """Minúsculas y sin tildes, para comparar respuestas."""
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def sin_menciones(texto):
    return re.sub(r"@\S+", " ", texto)


def palabras(texto):
    return re.findall(r"[a-z0-9']+", normalizar(sin_menciones(texto)))


def letra_elegida(texto, letras):
    """Si el mensaje es algo como "B", "la c" o "creo que es la A", devuelve esa letra.

    Si hay dudas (dos letras distintas, mensaje largo...) devuelve None.
    """
    pals = palabras(texto)
    if not pals or len(pals) > 6:
        return None
    encontradas = {p for p in pals if p in letras}
    return encontradas.pop() if len(encontradas) == 1 else None


def largo_mastodon(texto):
    """Longitud como la cuenta Mastodon: cada enlace cuenta como 23 caracteres."""
    return len(re.sub(r"https?://\S+", "x" * 23, texto))


def fecha_limite(ctx):
    dias = ctx.ajustes.get("dias_maximos", 7)
    return (ctx.ahora + timedelta(days=dias)).strftime("%d/%m")
