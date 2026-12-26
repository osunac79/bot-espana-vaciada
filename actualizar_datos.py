#!/usr/bin/env python3
"""Descarga del INE la población de cada municipio y crea datos/municipios.csv.

Esto activa el juego "¿Más o menos?". Se ejecuta desde GitHub (pestaña Actions →
"Actualizar datos del INE" → Run workflow), porque ahí sí hay conexión con el INE.

El INE publica la población municipal en una tabla por provincia
("Albacete: Población por municipios y sexo", "Alicante: ...", etc.), con números de
tabla seguidos (2855 es Albacete, 2856 Alicante...). El programa recorre ese rango,
se queda con las tablas que traen municipios (nombre con código de 5 cifras, p. ej.
"02021 Casas de Juan Núñez") y junta todo en un único CSV.

IMPORTANTE: el formato exacto de los nombres de serie no se ha podido comprobar contra
el INE real. Si algo no cuadra, el programa lo dice y enseña lo que recibe.

Uso:
    python actualizar_datos.py                   # descarga y crea el CSV
    python actualizar_datos.py --diagnostico     # solo enseña cómo llegan los datos
    python actualizar_datos.py --archivo x.json  # lee un JSON ya descargado
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}?nult=30"   # (solo para --archivo / pruebas)
URL_CSV = "https://www.ine.es/jaxiT3/files/t/csv_bd/{tabla}.csv"   # tabla completa, separada por tabuladores
TABLAS_POR_DEFECTO = (2854, 2920)      # rango donde están las tablas provinciales
PALABRAS_TOTAL = {"total", "ambos sexos"}
PALABRAS_SEXO = {"total", "ambos sexos", "hombres", "mujeres"}

PROVINCIAS = {
    "01": "Araba/Álava", "02": "Albacete", "03": "Alicante/Alacant", "04": "Almería", "05": "Ávila",
    "06": "Badajoz", "07": "Balears, Illes", "08": "Barcelona", "09": "Burgos", "10": "Cáceres",
    "11": "Cádiz", "12": "Castellón/Castelló", "13": "Ciudad Real", "14": "Córdoba", "15": "Coruña, A",
    "16": "Cuenca", "17": "Girona", "18": "Granada", "19": "Guadalajara", "20": "Gipuzkoa",
    "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida", "26": "Rioja, La",
    "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia", "31": "Navarra", "32": "Ourense",
    "33": "Asturias", "34": "Palencia", "35": "Palmas, Las", "36": "Pontevedra", "37": "Salamanca",
    "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla", "42": "Soria",
    "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia/València", "47": "Valladolid",
    "48": "Bizkaia", "49": "Zamora", "50": "Zaragoza", "51": "Ceuta", "52": "Melilla",
}

_CODIGO = re.compile(r"^\s*(\d{5})\s+(.+?)\s*$")


def interpretar_nombre(nombre):
    """'02021 Casas de Juan Núñez. Total.' -> (codigo, municipio, provincia, es_total)

    No importa el orden de las partes: busca la que empieza por un código de 5 cifras
    (el municipio) y las que dicen Total / Hombres / Mujeres (el sexo).
    Si la serie no es de un municipio, devuelve codigo ''."""
    partes = [p.strip().rstrip(".").strip() for p in nombre.split(". ") if p.strip()]
    codigo = municipio = ""
    sexos = []
    for p in partes:
        m = _CODIGO.match(p)
        if m and not codigo:
            codigo, municipio = m.group(1), m.group(2)
        elif p.lower() in PALABRAS_SEXO:
            sexos.append(p.lower())
    es_total = (not sexos) or any(s in PALABRAS_TOTAL for s in sexos)
    if sexos and not any(s in PALABRAS_TOTAL for s in sexos):
        es_total = False
    provincia = PROVINCIAS.get(codigo[:2], "") if codigo else ""
    return codigo, municipio, provincia, es_total


def extraer(series):
    filas = {}
    for s in series:
        codigo, municipio, provincia, es_total = interpretar_nombre(s.get("Nombre", ""))
        datos = [d for d in s.get("Data", []) if d.get("Valor") is not None]
        if not codigo or not es_total or not datos:
            continue
        ultimo = max(datos, key=lambda d: d.get("Fecha", 0))
        por_anio = {d.get("Anyo"): int(round(float(d["Valor"]))) for d in datos}
        filas[codigo] = {"municipio": municipio, "provincia": provincia,
                         "habitantes": int(round(float(ultimo["Valor"]))),
                         "anio": ultimo.get("Anyo", ""),
                         # evolución, para la explicación de "¿Más o menos?" (vacío si no hay dato)
                         "hab_2000": por_anio.get(2000, ""),
                         "hab_2018": por_anio.get(2018, "")}
    return list(filas.values())


def _numero(texto):
    """'1.349' -> 1349 ; '1349,0' -> 1349 ; otra cosa -> None"""
    t = texto.strip().strip('"').replace(".", "").replace(",", ".")
    try:
        return int(round(float(t)))
    except ValueError:
        return None


def extraer_csv(texto):
    """Lee un CSV del INE (una tabla provincial) de forma tolerante con el formato:
    busca en cada línea el municipio (código de 5 cifras + nombre), el sexo, el año y
    el valor (el último campo). Devuelve filas como `extraer`."""
    historia = {}     # codigo -> {"municipio": ..., "datos": {anio: valor}}
    for linea in texto.splitlines():
        sep = "\t" if "\t" in linea else ";"
        campos = [c.strip().strip('"').strip() for c in linea.split(sep)]
        if len(campos) < 3:
            continue
        codigo = municipio = ""
        for c in campos:
            m = _CODIGO.match(c)
            if m:
                codigo, municipio = m.group(1), m.group(2)
                break
        if not codigo:
            continue
        sexos = [c.lower() for c in campos if c.lower() in PALABRAS_SEXO]
        if sexos and not any(s in PALABRAS_TOTAL for s in sexos):
            continue
        anio = None
        for c in campos:
            m = re.search(r"\b(19\d\d|20\d\d)\b", c)
            if m and not _CODIGO.match(c):
                anio = int(m.group(1))
                break
        valor = _numero(campos[-1])
        if anio is None or valor is None:
            continue
        reg = historia.setdefault(codigo, {"municipio": municipio, "datos": {}})
        reg["datos"][anio] = valor
    filas = []
    for codigo, reg in historia.items():
        ultimo = max(reg["datos"])
        filas.append({"municipio": reg["municipio"], "provincia": PROVINCIAS.get(codigo[:2], ""),
                      "habitantes": reg["datos"][ultimo], "anio": ultimo,
                      "hab_2000": reg["datos"].get(2000, ""), "hab_2018": reg["datos"].get(2018, "")})
    return filas


def descargar_csv(tabla):
    r = requests.get(URL_CSV.format(tabla=tabla), timeout=120)
    if r.status_code != 200:
        return None
    return r.content.decode("utf-8-sig", errors="replace")


def depurar(filas):
    """Quita lo que no son municipios actuales: filas sin provincia reconocida (tablas que
    no son municipales) y municipios con último dato antiguo (fusionados o desaparecidos)."""
    con_provincia = [f for f in filas if f["provincia"]]
    if not con_provincia:
        return []
    ultimo = max(f["anio"] for f in con_provincia)
    vigentes = [f for f in con_provincia if f["anio"] == ultimo]
    print(f"Año más reciente: {ultimo}. Municipios vigentes: {len(vigentes)} "
          f"(descartados: {len(filas) - len(vigentes)})")
    return vigentes


def descargar_tabla(tabla):
    r = requests.get(URL.format(tabla=tabla), timeout=120)
    if r.status_code != 200:
        return None
    try:
        return r.json()
    except ValueError:
        return None


def mostrar(series, tabla=""):
    print(f"Tabla {tabla}: {len(series)} series. Primeros nombres recibidos:")
    for s in series[:4]:
        print("   ", repr(s.get("Nombre")), "->", interpretar_nombre(s.get("Nombre", "")))


def principal():
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnostico", action="store_true")
    ap.add_argument("--archivo")
    ap.add_argument("--salida", default=str(RAIZ / "datos" / "municipios.csv"))
    args = ap.parse_args()

    filas = []
    if args.archivo:
        series = json.loads(Path(args.archivo).read_text(encoding="utf-8"))
        mostrar(series, args.archivo)
        filas = extraer(series)
    else:
        with open(RAIZ / "ajustes.json", encoding="utf-8") as f:
            ajustes = json.load(f)
        desde, hasta = ajustes.get("ine_tablas_municipios", TABLAS_POR_DEFECTO)
        mostradas = 0
        tablas_buenas = 0
        for tabla in range(desde, hasta + 1):
            texto = descargar_csv(tabla)
            if not texto:
                print(f"Tabla {tabla}: no disponible, la salto")
                continue
            nuevas = extraer_csv(texto)
            if nuevas:
                tablas_buenas += 1
                print(f"Tabla {tabla}: {len(nuevas)} municipios ({nuevas[0]['provincia'] or '?'})")
                filas.extend(nuevas)
            elif mostradas < 4:
                # tabla sin municipios: enseñamos cómo empieza, por si hay que ajustar el formato
                mostradas += 1
                print(f"Tabla {tabla}: sin municipios reconocidos. Así empieza:")
                for l in texto.splitlines()[:6]:
                    print("    ", l[:160])
        if args.diagnostico:
            return
        print(f"Tablas con municipios: {tablas_buenas}")

    filas = depurar(filas)
    if len(filas) < 1000:
        sys.exit(f"ERROR: solo he podido leer {len(filas)} municipios (se esperaban miles). "
                 "Copia el texto de arriba y se ajusta el formato.")
    filas.sort(key=lambda f: (f["municipio"], f["provincia"]))
    with open(args.salida, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["municipio", "provincia", "habitantes", "anio", "hab_2000", "hab_2018"])
        w.writeheader()
        w.writerows(filas)
    print(f"OK: {len(filas)} municipios guardados en {args.salida}")


if __name__ == "__main__":
    principal()
