"""Detecta solo los juegos de esta carpeta.

Para añadir un juego basta con crear un archivo nuevo aquí (mira _plantilla.py).
Los archivos que empiezan por "_" se ignoran.
"""
import importlib
import inspect
import pkgutil

from .base import Juego


def cargar_juegos(desactivados=()):
    juegos = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_") or info.name == "base":
            continue
        modulo = importlib.import_module(f"{__name__}.{info.name}")
        for _, clase in inspect.getmembers(modulo, inspect.isclass):
            if (issubclass(clase, Juego) and clase is not Juego
                    and clase.__module__ == modulo.__name__
                    and clase.id and clase.id not in desactivados):
                juegos.append(clase())
    return juegos
