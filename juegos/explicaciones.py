"""Ayudas para escribir la explicación larga de un juego (la que sale tras la solución).

Formato fijo, para que todos los juegos se vean igual:

    📖 PARA ENTENDERLO        qué significa el dato
    🔎 ¿POR QUÉ PASA?         causas y matices
    💡 CONCEPTO               una definición del glosario (datos/conceptos.json)
    🧭 Compruébalo tú         enlace a la fuente oficial

Este archivo no es un juego: el bot lo ignora al buscar juegos porque no contiene
ninguna clase que herede de `Juego`.
"""
import json

from .base import largo_mastodon

LIMITE_POR_DEFECTO = 1500


def cargar_glosario(carpeta_datos):
    try:
        with open(carpeta_datos / "conceptos.json", encoding="utf-8") as f:
            return json.load(f)["conceptos"]
    except (OSError, ValueError, KeyError):
        return {}


def bloque_concepto(carpeta_datos, concepto_id):
    ficha = cargar_glosario(carpeta_datos).get(concepto_id)
    if not ficha:
        return ""
    return f"💡 CONCEPTO · {ficha['termino']}\n{ficha['definicion']}"


def componer(significa, por_que, concepto_id="", enlace="", carpeta_datos=None,
             limite=LIMITE_POR_DEFECTO):
    """Une los bloques y se asegura de que cabe; si no, quita el concepto y luego recorta."""
    cabecera = f"📖 PARA ENTENDERLO\n{significa}"
    causas = f"🔎 ¿POR QUÉ PASA?\n{por_que}"
    concepto = bloque_concepto(carpeta_datos, concepto_id) if (concepto_id and carpeta_datos) else ""
    pie = f"🧭 Compruébalo tú: {enlace}" if enlace else ""

    for con_concepto in (True, False):
        bloques = [cabecera, causas, concepto if con_concepto else "", pie]
        texto = "\n\n".join(b for b in bloques if b)
        if largo_mastodon(texto) <= limite:
            return texto

    # último recurso: recortar el bloque de causas por la última frase que quepa
    base = "\n\n".join(b for b in [cabecera, "{}", pie] if b)
    hueco = limite - largo_mastodon(base.replace("{}", ""))
    frases = por_que.split(". ")
    recorte = ""
    for frase in frases:
        candidato = (recorte + ". " if recorte else "") + frase
        if largo_mastodon("🔎 ¿POR QUÉ PASA?\n" + candidato) > hueco:
            break
        recorte = candidato
    causas = "🔎 ¿POR QUÉ PASA?\n" + (recorte.rstrip(".") + "." if recorte else "")
    return "\n\n".join(b for b in [cabecera, causas, pie] if b)
