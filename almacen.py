"""Guarda y lee el estado del bot (estado.json): partida en curso, rotación y ranking."""
import json
import os
import tempfile


def cargar(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            estado = json.load(f)
    except (OSError, ValueError):
        estado = {}
    estado.setdefault("juegos", {})
    estado.setdefault("ranking", {})
    estado.setdefault("partida", None)
    estado.setdefault("ultima_notificacion", None)
    estado.setdefault("ultimo_cierre", None)
    estado.setdefault("explicacion_pendiente", None)
    return estado


def guardar(ruta, estado):
    """Escribe en un fichero temporal y luego lo renombra, para no dejarlo a medias."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    fd, tmp = tempfile.mkstemp(dir=carpeta, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, ruta)


def sumar_puntos(estado, acct, puntos, ahora):
    ficha = estado["ranking"].setdefault(acct, {"total": 0, "meses": {}})
    ficha["total"] += puntos
    mes = ahora.strftime("%Y-%m")
    ficha["meses"][mes] = ficha["meses"].get(mes, 0) + puntos


def clasificacion(estado, ahora, n=3, solo_mes=True):
    mes = ahora.strftime("%Y-%m")
    filas = []
    for acct, ficha in estado["ranking"].items():
        puntos = ficha["meses"].get(mes, 0) if solo_mes else ficha["total"]
        if puntos > 0:
            filas.append((acct, puntos))
    filas.sort(key=lambda f: (-f[1], f[0]))
    return filas[:n]
