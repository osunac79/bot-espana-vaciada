#!/usr/bin/env python3
"""Descarga del INE la población de cada municipio y crea datos/municipios.csv.

Esto activa el juego "¿Más o menos?". Se ejecuta desde GitHub (pestaña Actions →
"Actualizar datos del INE" → Run workflow), porque ahí sí hay conexión con el INE.

IMPORTANTE: la tabla del INE (ajustes.json → "ine_tabla_municipios") y el formato de
los nombres de las series se han escrito sin poder comprobarlos contra el INE real.
Si algo no cuadra, el programa lo dice claramente y enseña los primeros nombres que
recibe; copia ese texto y se ajusta en un minuto.

Uso:
    python actualizar_datos.py                 # descarga y crea el CSV
    python actualizar_datos.py --diagnostico   # solo enseña cómo llegan los datos
    python actualizar_datos.py --archivo x.json  # lee un JSON ya descargado
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}?nult=30"   # últimos 30 datos de cada serie
PALABRAS_NO_PROVINCIA = {"total", "hombres", "mujeres", "habitantes", "personas",
                         "dato base", "ambos sexos", "poblacion", "población"}


def interpretar_nombre(nombre):
    """"Municipio. Provincia. Total. Habitantes." -> (municipio, provincia, es_total)"""
    partes = [p.strip().rstrip(".") for p in nombre.split(". ") if p.strip()]
    if not partes:
        return "", "", False
    municipio = partes[0]
    resto = [p.lower() for p in partes[1:]]
    es_total = "total" in resto or "ambos sexos" in resto
    provincia = ""
    if len(partes) > 2 and partes[1].lower() not in PALABRAS_NO_PROVINCIA:
        provincia = partes[1]
    return municipio, provincia, es_total


def extraer(series):
    filas = []
    for s in series:
        municipio, provincia, es_total = interpretar_nombre(s.get("Nombre", ""))
        datos = [d for d in s.get("Data", []) if d.get("Valor") is not None]
        if not municipio or not es_total or not datos:
            continue
        ultimo = max(datos, key=lambda d: d.get("Fecha", 0))
        por_anio = {d.get("Anyo"): int(round(float(d["Valor"]))) for d in datos}
        filas.append({"municipio": municipio, "provincia": provincia,
                      "habitantes": int(round(float(ultimo["Valor"]))),
                      "anio": ultimo.get("Anyo", ""),
                      # evolución, para la explicación de "¿Más o menos?" (vacío si no hay dato)
                      "hab_2000": por_anio.get(2000, ""),
                      "hab_2018": por_anio.get(2018, "")})
    return filas


def principal():
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnostico", action="store_true")
    ap.add_argument("--archivo")
    ap.add_argument("--salida", default=str(RAIZ / "datos" / "municipios.csv"))
    args = ap.parse_args()

    if args.archivo:
        series = json.loads(Path(args.archivo).read_text(encoding="utf-8"))
    else:
        with open(RAIZ / "ajustes.json", encoding="utf-8") as f:
            tabla = json.load(f)["ine_tabla_municipios"]
        r = requests.get(URL.format(tabla=tabla), timeout=120)
        r.raise_for_status()
        series = r.json()

    print(f"Series recibidas: {len(series)}")
    print("Primeros nombres recibidos (por si hay que ajustar algo):")
    for s in series[:5]:
        print("   ", repr(s.get("Nombre")), "->", interpretar_nombre(s.get("Nombre", "")))
    if args.diagnostico:
        return

    filas = extraer(series)
    if len(filas) < 1000:
        sys.exit(f"ERROR: solo he podido leer {len(filas)} municipios (se esperaban miles). "
                 "Copia el texto de arriba y se ajusta el formato.")
    filas.sort(key=lambda f: f["municipio"])
    with open(args.salida, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["municipio", "provincia", "habitantes", "anio", "hab_2000", "hab_2018"])
        w.writeheader()
        w.writerows(filas)
    print(f"OK: {len(filas)} municipios guardados en {args.salida}")


if __name__ == "__main__":
    principal()
