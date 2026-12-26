"""Verdad o trola: tres frases, una es falsa. Las preguntas salen de datos/verdad_o_trola.json."""
import json

from .base import Juego, fecha_limite, letra_elegida
from .explicaciones import componer

LETRAS = "abc"


class VerdadOTrola(Juego):
    id = "verdad_o_trola"
    nombre = "Verdad o trola"

    def _banco(self, ctx):
        with open(ctx.carpeta_datos / "verdad_o_trola.json", encoding="utf-8") as f:
            return json.load(f)["preguntas"]

    def disponible(self, ctx):
        try:
            return len(self._banco(ctx)) > 0
        except (OSError, ValueError, KeyError):
            return False

    def nueva_partida(self, ctx):
        banco = self._banco(ctx)
        usadas = ctx.memoria.setdefault("usadas", [])
        libres = [p for p in banco if p["id"] not in usadas]
        if not libres:          # se acabaron: empezamos otra vuelta
            usadas.clear()
            libres = banco
        pregunta = ctx.rng.choice(libres)
        usadas.append(pregunta["id"])

        frases = [(t, False) for t in pregunta["verdaderas"]] + [(pregunta["falsa"], True)]
        ctx.rng.shuffle(frases)
        lineas = [f"{LETRAS[i].upper()}) {texto}" for i, (texto, _) in enumerate(frases)]
        letra_falsa = next(LETRAS[i] for i, (_, es_falsa) in enumerate(frases) if es_falsa)
        letras_ciertas = [LETRAS[i] for i, (_, es_falsa) in enumerate(frases) if not es_falsa]

        texto = (
            "🕵️ VERDAD O TROLA · España vaciada\n\n"
            "Una de estas 3 frases es FALSA. ¿Cuál?\n\n"
            + "\n".join(lineas)
            + "\n\nResponde con A, B o C 👇\n"
            f"⏳ Hasta el {fecha_limite(ctx)} o hasta que alguien acierte"
        )
        return {"texto": texto, "datos": {
            "pregunta_id": pregunta["id"],
            "letra_falsa": letra_falsa,
            "letras_ciertas": letras_ciertas,
            "texto_falsa": pregunta["falsa"],
            "correccion": pregunta["correccion"],
            "fuente": pregunta["fuente"],
            "explicacion": pregunta.get("explicacion"),
        }}

    def comprobar(self, partida, texto):
        letra = letra_elegida(texto, LETRAS)
        if letra is None:
            return "ignorar"
        return "correcta" if letra == partida["datos"]["letra_falsa"] else "incorrecta"

    def solucion(self, partida):
        d = partida["datos"]
        a, b = (x.upper() for x in d["letras_ciertas"])
        return (
            f"La falsa era la {d['letra_falsa'].upper()}: «{d['texto_falsa']}»\n"
            f"{d['correccion']}\n"
            f"✔️ La {a} y la {b} son ciertas.\n"
            f"📌 Fuente: {d['fuente']}"
        )

    def explicacion(self, partida, carpeta_datos, limite=1500):
        e = partida["datos"].get("explicacion")
        if not e:
            return None
        return componer(e["significa"], e["por_que"], e.get("concepto", ""), e.get("enlace", ""),
                        carpeta_datos, limite)
