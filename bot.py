#!/usr/bin/env python3
"""Motor del bot "España vaciada" para Mastodon.

Cada vez que se ejecuta hace una "vuelta":
  1. Lee las menciones nuevas y corrige las respuestas del juego en curso.
  2. Si alguien acierta, o pasan los días máximos, publica la solución.
  3. Si no hay juego en curso y ya es la hora, publica el siguiente juego de la rotación.

Uso normal (GitHub Actions lo hace solo):  python bot.py
Probar sin publicar nada:                  python bot.py --simulacro
"""
import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import almacen
from cliente import ClienteMastodon, ClienteSimulado
from juegos import cargar_juegos
from juegos.base import Contexto, largo_mastodon, palabras

RAIZ = Path(__file__).resolve().parent


def cargar_ajustes(ruta=None):
    with open(ruta or RAIZ / "ajustes.json", encoding="utf-8") as f:
        return json.load(f)


# ---------- construcción de textos ----------

def con_pie(texto, ajustes):
    return f"{texto}\n\n{ajustes['hashtags']}"


def construir_solucion(juego, partida, ganador, ajustes, estado, ahora, con_explicacion=False):
    """Cabecera + solución + ranking + hashtags, recortando si no cabe."""
    if ganador:
        cabecera = f"🎉 ¡Acierto de @{ganador}!"
    else:
        cabecera = "⌛ Se acabó el tiempo y nadie ha acertado."
    cuerpo = juego.solucion(partida)

    ranking = ""
    if ajustes.get("ranking") and ganador:
        top = almacen.clasificacion(estado, ahora, n=3)
        if top:
            lista = " · ".join(f"{a} {p}" for a, p in top)
            ranking = (f"🏆 +{ajustes['puntos_por_acierto']} puntos · "
                       f"Ranking del mes: {lista}")
    aviso = "📖 Debajo, la explicación para entenderlo mejor.\n" if con_explicacion else ""
    pie = aviso + "Mañana, nuevo juego 🗺️\n\n" + ajustes["hashtags"]

    limite = ajustes["limite_caracteres"]
    for partes in ([cabecera, cuerpo, ranking, pie],
                   [cabecera, cuerpo, pie],
                   [cabecera, cuerpo, ajustes["hashtags"]]):
        texto = "\n\n".join(p for p in partes if p)
        if largo_mastodon(texto) <= limite:
            return texto
    return texto[:limite - 1] + "…"


# ---------- una vuelta del bot ----------

def _contexto(juego, estado, ahora, rng, carpeta_datos, ajustes):
    memoria = estado["juegos"].setdefault(juego.id, {}).setdefault("memoria", {})
    return Contexto(ahora=ahora, rng=rng, carpeta_datos=carpeta_datos,
                    memoria=memoria, ajustes=ajustes)


def tick(cliente, estado, juegos, ajustes, ahora, rng, carpeta_datos):
    """Una vuelta completa. Devuelve una lista de textos con lo que ha pasado."""
    eventos = []
    ahora = ahora.astimezone(ZoneInfo(ajustes["zona_horaria"]))
    por_id = {j.id: j for j in juegos}

    # --- 0. explicación que quedó sin publicar en una vuelta anterior ---
    pendiente = estado.get("explicacion_pendiente")
    if pendiente:
        if _enviar_explicacion(cliente, estado, pendiente["texto"], pendiente["responder_a"], ajustes):
            eventos.append("explicación pendiente publicada")

    # --- 1. menciones ---
    if estado.get("ultima_notificacion") is None:
        # primera ejecución: ignoramos lo anterior
        estado["ultima_notificacion"] = cliente.ultima_notificacion_id() or "0"

    ganador = None
    for m in cliente.menciones(estado["ultima_notificacion"]):
        estado["ultima_notificacion"] = m["notif_id"]
        palabras_msg = palabras(m["texto"])

        if ajustes.get("ranking") and "ranking" in palabras_msg:
            top = almacen.clasificacion(estado, ahora, n=5)
            lista = "\n".join(f"{i}. {a}: {p}" for i, (a, p) in enumerate(top, 1)) \
                or "Todavía no hay puntos este mes. ¡Sé el primero!"
            cliente.publicar(f"@{m['acct']} 🏆 Ranking del mes:\n{lista}",
                             ajustes["visibilidad_respuestas"], m["status_id"])
            continue

        partida = estado.get("partida")
        if not partida:
            continue
        juego = por_id.get(partida["juego"])
        if juego is None:
            continue
        if m["creado"] < datetime.fromisoformat(partida["inicio"]):
            continue
        usados = partida["intentos"].get(m["acct"], 0)
        if usados >= juego.intentos_por_jugador:
            continue
        resultado = juego.comprobar(partida, m["texto"])
        if resultado == "ignorar":
            continue
        partida["intentos"][m["acct"]] = usados + 1
        if resultado == "correcta":
            ganador = m["acct"]
            break
        cliente.publicar(
            f"@{m['acct']} ❌ ¡Casi! Esa no es. (Solo hay un intento por persona.)",
            ajustes["visibilidad_respuestas"], m["status_id"])
        eventos.append(f"fallo de {m['acct']}")

    # --- 2. cerrar el juego ---
    partida = estado.get("partida")
    if partida:
        juego = por_id.get(partida["juego"])
        caducada = ahora >= (datetime.fromisoformat(partida["inicio"])
                             + timedelta(days=ajustes["dias_maximos"]))
        if juego is None:
            eventos.append(f"juego {partida['juego']} ya no existe: se descarta")
            estado["partida"] = None
        elif ganador or caducada:
            if ganador:
                almacen.sumar_puntos(estado, ganador, ajustes["puntos_por_acierto"], ahora)
            explicacion = _preparar_explicacion(juego, partida, ajustes, carpeta_datos, eventos)
            texto = construir_solucion(juego, partida, ganador, ajustes, estado, ahora,
                                       con_explicacion=bool(explicacion))
            solucion_id = cliente.publicar(texto, ajustes["visibilidad_pregunta"], partida["toot_id"])
            estado["partida"] = None
            estado["ultimo_cierre"] = ahora.date().isoformat()
            if explicacion:
                _enviar_explicacion(cliente, estado, explicacion, solucion_id, ajustes)
            eventos.append(f"cerrado {juego.id}: " + (f"ganó {ganador}" if ganador else "sin acierto"))

    # --- 3. juego nuevo ---
    hoy = ahora.date().isoformat()
    if (not estado.get("partida") and ahora.hour >= ajustes["hora_publicacion"]
            and estado.get("ultimo_cierre") != hoy):
        eventos.append(_iniciar_juego(cliente, estado, juegos, ajustes, ahora, rng, carpeta_datos))
    return [e for e in eventos if e]


def _preparar_explicacion(juego, partida, ajustes, carpeta_datos, eventos):
    """Pide al juego su explicación larga. Un fallo aquí nunca debe impedir cerrar el juego."""
    try:
        texto = juego.explicacion(partida, carpeta_datos, ajustes.get("largo_maximo_explicacion", 1500))
    except Exception as error:
        print(f"AVISO: {juego.id} falló al crear la explicación: {error}", file=sys.stderr)
        return None
    if not texto:
        return None
    if largo_mastodon(texto) > ajustes["limite_caracteres"]:
        texto = texto[:ajustes["limite_caracteres"] - 1] + "…"
        eventos.append(f"AVISO: la explicación de {juego.id} era demasiado larga y se ha recortado")
    return texto


def _enviar_explicacion(cliente, estado, texto, responder_a, ajustes):
    """Publica la explicación como respuesta a la solución. Si falla, la guarda para reintentar."""
    try:
        cliente.publicar(texto, ajustes["visibilidad_pregunta"], responder_a)
    except Exception as error:
        print(f"AVISO: no se pudo publicar la explicación (se reintentará): {error}", file=sys.stderr)
        estado["explicacion_pendiente"] = {"texto": texto, "responder_a": responder_a}
        return False
    estado["explicacion_pendiente"] = None
    return True


def _iniciar_juego(cliente, estado, juegos, ajustes, ahora, rng, carpeta_datos):
    def ctx_de(j):
        return _contexto(j, estado, ahora, rng, carpeta_datos, ajustes)

    candidatos = [j for j in juegos if j.disponible(ctx_de(j))]
    # rotación: primero el juego que lleva más tiempo sin salir
    candidatos.sort(key=lambda j: (estado["juegos"].get(j.id, {}).get("ultima_vez", ""), j.id))
    for juego in candidatos:
        texto = None
        for _ in range(5):                       # si la pregunta no cabe, probamos otra
            try:
                nueva = juego.nueva_partida(ctx_de(juego))
            except Exception as error:           # un juego roto no debe tumbar al bot
                print(f"AVISO: {juego.id} falló al crear partida: {error}", file=sys.stderr)
                break
            candidato = con_pie(nueva["texto"], ajustes)
            if largo_mastodon(candidato) <= ajustes["limite_caracteres"]:
                texto = candidato
                break
        if texto is None:
            continue
        toot_id = cliente.publicar(texto, ajustes["visibilidad_pregunta"])
        estado["partida"] = {"juego": juego.id, "toot_id": toot_id,
                             "inicio": ahora.isoformat(), "datos": nueva["datos"],
                             "intentos": {}}
        estado["juegos"].setdefault(juego.id, {})["ultima_vez"] = ahora.isoformat()
        return f"publicado {juego.id}"
    return "no hay ningún juego disponible"


# ---------- línea de comandos ----------

def principal():
    ap = argparse.ArgumentParser(description="Bot España vaciada (Mastodon)")
    ap.add_argument("--simulacro", action="store_true",
                    help="no publica nada: enseña los toots por pantalla")
    ap.add_argument("--responder", metavar='"usuario: texto"',
                    help='(simulacro) simula que alguien responde, p. ej. "ana: B"')
    ap.add_argument("--avanzar-dias", type=float, default=0,
                    help="(simulacro) adelanta el reloj estos días")
    args = ap.parse_args()

    ajustes = cargar_ajustes()
    juegos = cargar_juegos(ajustes["juegos_desactivados"])
    carpeta_datos = RAIZ / "datos"
    rng = random.Random()

    if args.simulacro:
        ruta_estado = RAIZ / "estado_simulacro.json"
        estado = almacen.cargar(ruta_estado)
        ahora = datetime.now(ZoneInfo(ajustes["zona_horaria"]))
        ahora += timedelta(days=estado.get("sim_dias", 0) + args.avanzar_dias)
        estado["sim_dias"] = estado.get("sim_dias", 0) + args.avanzar_dias
        # en simulacro forzamos que ya sea la hora de publicar, para ver el juego al momento
        ahora = ahora.replace(hour=max(ahora.hour, ajustes["hora_publicacion"]), minute=30)
        cliente = ClienteSimulado(estado.get("sim_id", 1000))
        if estado.get("ultima_notificacion") is None:
            estado["ultima_notificacion"] = "0"
        if args.responder:
            usuario, _, texto = args.responder.partition(":")
            cliente.anadir_mencion(usuario.strip(), texto.strip(), ahora)
    else:
        url, token = os.environ.get("MASTODON_URL"), os.environ.get("MASTODON_TOKEN")
        if not url or not token:
            sys.exit("Faltan MASTODON_URL y MASTODON_TOKEN (mira el README, paso 4).")
        ruta_estado = RAIZ / "estado.json"
        estado = almacen.cargar(ruta_estado)
        ahora = datetime.now(ZoneInfo(ajustes["zona_horaria"]))
        cliente = ClienteMastodon(url, token)

    eventos = tick(cliente, estado, juegos, ajustes, ahora, rng, carpeta_datos)
    if args.simulacro:
        estado["sim_id"] = cliente.siguiente_id
    almacen.guardar(ruta_estado, estado)
    for e in eventos:
        print("·", e)
    if not eventos:
        print("· nada que hacer ahora mismo")


if __name__ == "__main__":
    principal()
