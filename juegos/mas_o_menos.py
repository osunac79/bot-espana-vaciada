""""¿Más o menos?": dos pueblos pequeños, ¿cuál tiene más habitantes?

Usa datos/municipios.csv, que genera actualizar_datos.py con datos del INE.
Columnas: municipio, provincia, habitantes, anio  (y, opcionales: hab_2000, hab_2018)
Si el fichero no existe, el juego se salta solo. Las columnas opcionales alimentan la
explicación ("este pueblo ha perdido un X % desde 2000"); si faltan, se explica sin ellas.
"""
import csv
import re

from .base import Juego, fecha_limite, letra_elegida, normalizar, sin_menciones
from .explicaciones import componer

MIN_HABITANTES = 50       # evita pueblos casi vacíos
MAX_HABITANTES = 4999     # "España vaciada": menos de 5.000 habitantes
RATIO_MIN, RATIO_MAX = 1.15, 3.0   # ni empates raros ni preguntas obvias
ARTICULOS = r"(El|La|Los|Las|Lo|L'|Les|Els|Es|Sa|O|A|Os|As)"
CONCEPTOS = ["padron", "saldo_migratorio", "saldo_vegetativo", "crecimiento",
             "municipio_pequeno", "nucleo"]          # rotan de una partida a otra
ENLACE = "https://www.ine.es/dynt3/metadatos/RespuestaDatos.html?oper=22"

TEXTO_PIERDE = ("En los pueblos pequeños, el MITECO explica la pérdida de población de 2011 a 2017 "
                "por dos factores: más defunciones que nacimientos y la salida de personas, "
                "sobre todo mujeres y jóvenes.")
TEXTO_GANA = ("Que un pueblo gane habitantes encaja con lo que ocurre en conjunto desde 2018: según el "
              "MITECO, el 79 % de los municipios pequeños de entonces tiene hoy más llegadas que salidas.")
TEXTO_MIXTO = ("Cada pueblo tiene su propia historia: en municipios tan pequeños, unas pocas decenas de "
               "personas que llegan o se van cambian mucho la cifra.")
TEXTO_SIN_HISTORIA = ("En pueblos tan pequeños, unas pocas personas que llegan o se van cambian la cifra "
                      "de forma visible: por eso conviene mirar varios años y no solo uno.")
TEXTO_CONJUNTO = ("En el conjunto de los municipios de menos de 5.000 habitantes la tendencia ha cambiado: "
                  "perdieron 405.371 personas entre 2011 y 2017 y ganan población desde 2018.")


def limpiar_nombre(nombre):
    """El INE escribe "Coruña, A" o "Rasa (La)". Lo dejamos como "A Coruña" / "La Rasa"."""
    nombre = nombre.strip()
    m = re.match(rf"^(.*),\s*{ARTICULOS}$", nombre)
    if not m:
        m = re.match(rf"^(.*)\s*\({ARTICULOS}\)$", nombre)
    if m:
        art = m.group(2)
        sep = "" if art.endswith("'") else " "
        return f"{art}{sep}{m.group(1).strip()}"
    return nombre


def _entero(valor):
    try:
        return int(valor) if valor not in (None, "") else None
    except ValueError:
        return None


def cambio_desde(p, clave):
    """Variación porcentual respecto a hab_2000 / hab_2018, o None si no hay dato."""
    antes = p.get(clave)
    if not antes:
        return None
    return (p["habitantes"] - antes) / antes * 100


def frase_evolucion(p):
    cambio = cambio_desde(p, "hab_2000")
    if cambio is None:
        return ""
    signo = "+" if cambio >= 0 else "-"
    return (f"{p['nombre']} tenía {miles(p['hab_2000'])} habitantes en 2000 y tiene "
            f"{miles(p['habitantes'])} ({signo}{abs(round(cambio))} %).")


def miles(n):
    return f"{n:,}".replace(",", ".")


class MasOMenos(Juego):
    id = "mas_o_menos"
    nombre = "¿Más o menos?"

    def _filas(self, ctx):
        filas = []
        try:
            with open(ctx.carpeta_datos / "municipios.csv", encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    try:
                        hab = int(r["habitantes"])
                    except (ValueError, KeyError, TypeError):
                        continue
                    if MIN_HABITANTES <= hab <= MAX_HABITANTES and r.get("municipio"):
                        filas.append({
                            "nombre": limpiar_nombre(r["municipio"]),
                            "provincia": (r.get("provincia") or "").strip(),
                            "habitantes": hab,
                            "anio": (r.get("anio") or "").strip(),
                            "hab_2000": _entero(r.get("hab_2000")),
                            "hab_2018": _entero(r.get("hab_2018")),
                        })
        except OSError:
            return []
        return filas

    def disponible(self, ctx):
        return len(self._filas(ctx)) >= 20

    def nueva_partida(self, ctx):
        filas = self._filas(ctx)
        usados = ctx.memoria.setdefault("usados", [])
        elegido = None
        for _ in range(300):
            a, b = ctx.rng.sample(filas, 2)
            if a["nombre"] == b["nombre"] or a["habitantes"] == b["habitantes"]:
                continue
            if a["nombre"] in usados or b["nombre"] in usados:
                continue
            ratio = max(a["habitantes"], b["habitantes"]) / min(a["habitantes"], b["habitantes"])
            if RATIO_MIN <= ratio <= RATIO_MAX:
                elegido = (a, b)
                break
        if elegido is None:     # si no hay pareja ideal, vale cualquiera distinta
            a, b = next((x, y) for x in filas for y in filas
                        if x["nombre"] != y["nombre"] and x["habitantes"] != y["habitantes"])
            elegido = (a, b)
        a, b = elegido
        usados.extend([a["nombre"], b["nombre"]])
        del usados[:-300]       # solo recordamos los últimos 300

        def linea(letra, p):
            prov = f" ({p['provincia']})" if p["provincia"] else ""
            return f"{letra}) {p['nombre']}{prov}"

        texto = (
            "⚖️ ¿MÁS O MENOS? · España vaciada\n\n"
            "¿Qué municipio tiene MÁS habitantes?\n\n"
            f"{linea('A', a)}\n{linea('B', b)}\n\n"
            "Responde A, B o escribe el nombre 👇\n"
            f"⏳ Hasta el {fecha_limite(ctx)} o hasta que alguien acierte"
        )
        mayor = "a" if a["habitantes"] > b["habitantes"] else "b"
        n = ctx.memoria.get("concepto_n", 0)
        ctx.memoria["concepto_n"] = n + 1
        return {"texto": texto, "datos": {"a": a, "b": b, "mayor": mayor,
                                          "concepto": CONCEPTOS[n % len(CONCEPTOS)]}}

    def comprobar(self, partida, texto):
        d = partida["datos"]
        letra = letra_elegida(texto, "ab")
        if letra is None:
            limpio = normalizar(sin_menciones(texto))
            en_a = normalizar(d["a"]["nombre"]) in limpio
            en_b = normalizar(d["b"]["nombre"]) in limpio
            if en_a == en_b:     # ninguno, o los dos: no sabemos qué quiere decir
                return "ignorar"
            letra = "a" if en_a else "b"
        return "correcta" if letra == d["mayor"] else "incorrecta"

    def solucion(self, partida):
        d = partida["datos"]
        mayor, menor = (d["a"], d["b"]) if d["mayor"] == "a" else (d["b"], d["a"])
        anio = mayor["anio"] or "?"
        return (
            f"{mayor['nombre']} tiene más: {miles(mayor['habitantes'])} habitantes "
            f"frente a {miles(menor['habitantes'])} de {menor['nombre']}.\n"
            f"📌 Fuente: INE, Padrón (1 de enero de {anio})."
        )

    def explicacion(self, partida, carpeta_datos, limite=1500):
        d = partida["datos"]
        mayor, menor = (d["a"], d["b"]) if d["mayor"] == "a" else (d["b"], d["a"])
        significa = (f"{mayor['nombre']} tiene {miles(mayor['habitantes'])} habitantes y "
                     f"{menor['nombre']}, {miles(menor['habitantes'])}: "
                     f"{miles(mayor['habitantes'] - menor['habitantes'])} de diferencia.")
        evoluciones = [f for f in (frase_evolucion(mayor), frase_evolucion(menor)) if f]
        if evoluciones:
            significa += " " + " ".join(evoluciones)

        cambios = [c for c in (cambio_desde(mayor, "hab_2000"), cambio_desde(menor, "hab_2000"))
                   if c is not None]
        if cambios and min(cambios) <= -20:
            motivo = TEXTO_PIERDE
        elif cambios and min(cambios) > -20 and max(cambios) >= 10:
            motivo = TEXTO_GANA
        elif cambios:
            motivo = TEXTO_MIXTO
        else:
            motivo = TEXTO_SIN_HISTORIA
        return componer(significa, f"{motivo} {TEXTO_CONJUNTO}", d.get("concepto", ""), ENLACE,
                        carpeta_datos, limite)
