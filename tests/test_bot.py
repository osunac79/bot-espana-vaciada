"""Pruebas del bot con un Mastodon simulado.  Ejecutar:  python -m unittest discover -s tests -v"""
import json
import random
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import almacen                                   # noqa: E402
import bot                                       # noqa: E402
from cliente import ClienteSimulado, limpiar_html  # noqa: E402
from juegos import cargar_juegos                 # noqa: E402
from juegos.base import Contexto, largo_mastodon, letra_elegida  # noqa: E402
from juegos.mas_o_menos import MasOMenos, limpiar_nombre  # noqa: E402
from juegos.verdad_o_trola import VerdadOTrola   # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
LUNES = datetime(2026, 12, 7, 10, 15, tzinfo=MADRID)


def carpeta_datos_con_csv(con_csv=True):
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(RAIZ / "datos" / "verdad_o_trola.json", tmp)
    shutil.copy(RAIZ / "datos" / "conceptos.json", tmp)
    if con_csv:
        shutil.copy(RAIZ / "tests" / "datos_prueba" / "municipios.csv", tmp)
    return tmp


class Entorno:
    def __init__(self, con_csv=True, semilla=1):
        self.ajustes = bot.cargar_ajustes()
        self.juegos = cargar_juegos()
        self.cliente = ClienteSimulado(mostrar=False)
        self.estado = almacen.cargar("/nonexistent/estado.json")
        self.rng = random.Random(semilla)
        self.datos = carpeta_datos_con_csv(con_csv)

    def vuelta(self, ahora):
        return bot.tick(self.cliente, self.estado, self.juegos, self.ajustes,
                        ahora, self.rng, self.datos)

    def responde(self, acct, texto, cuando):
        self.cliente.anadir_mencion(acct, texto, cuando)


class TestDescubrimiento(unittest.TestCase):
    def test_encuentra_juegos_y_salta_plantilla(self):
        ids = {j.id for j in cargar_juegos()}
        self.assertEqual(ids, {"verdad_o_trola", "mas_o_menos"})

    def test_juegos_desactivados(self):
        ids = {j.id for j in cargar_juegos(["mas_o_menos"])}
        self.assertEqual(ids, {"verdad_o_trola"})


class TestRespuestas(unittest.TestCase):
    def test_letras(self):
        self.assertEqual(letra_elegida("B", "abc"), "b")
        self.assertEqual(letra_elegida("@bot creo que es la C", "abc"), "c")
        self.assertEqual(letra_elegida("Es la b, seguro", "abc"), "b")
        self.assertIsNone(letra_elegida("a la b", "abc"))          # dos letras: dudoso
        self.assertIsNone(letra_elegida("no tengo ni idea de esto, la verdad", "abc"))
        self.assertIsNone(letra_elegida("", "abc"))

    def test_html(self):
        self.assertEqual(limpiar_html('<p><span class="h-card"><a>@bot</a></span> B</p>'), "@bot B")

    def test_nombres_ine(self):
        self.assertEqual(limpiar_nombre("Coruña, A"), "A Coruña")
        self.assertEqual(limpiar_nombre("Rasa (La)"), "La Rasa")
        self.assertEqual(limpiar_nombre("Palmas de Gran Canaria, Las"), "Las Palmas de Gran Canaria")
        self.assertEqual(limpiar_nombre("Soria"), "Soria")


class TestTamanoToots(unittest.TestCase):
    """Todas las preguntas y soluciones del banco deben caber en 500 caracteres."""

    def test_banco_completo(self):
        env = Entorno()
        juego = VerdadOTrola()
        with open(RAIZ / "datos" / "verdad_o_trola.json", encoding="utf-8") as f:
            ids = [p["id"] for p in json.load(f)["preguntas"]]
        vistos = set()
        for semilla in range(60):                      # barajamos muchas veces
            ctx = Contexto(LUNES, random.Random(semilla), env.datos, {}, env.ajustes)
            p = juego.nueva_partida(ctx)
            vistos.add(p["datos"]["pregunta_id"])
            partida = {"datos": p["datos"]}
            self.assertLessEqual(len(bot.con_pie(p["texto"], env.ajustes)), 500, p["datos"]["pregunta_id"])  # las preguntas siguen siendo cortas
            for ganador in ("usuario_con_nombre_largo@mastodon.social", None):
                t = bot.construir_solucion(juego, partida, ganador, env.ajustes,
                                           {"ranking": {}}, LUNES)
                self.assertLessEqual(largo_mastodon(t), 2000, p["datos"]["pregunta_id"])
            expl = juego.explicacion(partida, env.datos, env.ajustes["largo_maximo_explicacion"])
            self.assertIn("📖 PARA ENTENDERLO", expl)
            self.assertIn("🔎 ¿POR QUÉ PASA?", expl)
            self.assertIn("💡 CONCEPTO", expl)               # el concepto del glosario existe
            self.assertIn("🧭 Compruébalo tú: http", expl)
            self.assertLessEqual(largo_mastodon(expl), env.ajustes["largo_maximo_explicacion"],
                                 p["datos"]["pregunta_id"])
        self.assertEqual(vistos, set(ids))

    def test_verdad_o_trola_corrige_bien(self):
        ctx = Contexto(LUNES, random.Random(3), carpeta_datos_con_csv(), {}, bot.cargar_ajustes())
        j = VerdadOTrola()
        p = j.nueva_partida(ctx)
        partida = {"datos": p["datos"]}
        falsa = p["datos"]["letra_falsa"]
        otra = next(l for l in "abc" if l != falsa)
        self.assertEqual(j.comprobar(partida, falsa.upper()), "correcta")
        self.assertEqual(j.comprobar(partida, f"la {otra}"), "incorrecta")
        self.assertEqual(j.comprobar(partida, "buenos días"), "ignorar")


class TestMasOMenos(unittest.TestCase):
    def test_no_disponible_sin_datos(self):
        ctx = Contexto(LUNES, random.Random(1), carpeta_datos_con_csv(con_csv=False), {}, bot.cargar_ajustes())
        self.assertFalse(MasOMenos().disponible(ctx))

    def test_partida_y_respuestas(self):
        ctx = Contexto(LUNES, random.Random(5), carpeta_datos_con_csv(), {}, bot.cargar_ajustes())
        j = MasOMenos()
        self.assertTrue(j.disponible(ctx))
        p = j.nueva_partida(ctx)
        partida = {"datos": p["datos"]}
        d = p["datos"]
        self.assertNotIn("Enorme", p["texto"])          # filtra los municipios grandes
        mayor, menor = d[d["mayor"]], d["b" if d["mayor"] == "a" else "a"]
        self.assertGreater(mayor["habitantes"], menor["habitantes"])
        self.assertEqual(j.comprobar(partida, d["mayor"].upper()), "correcta")
        self.assertEqual(j.comprobar(partida, mayor["nombre"].lower()), "correcta")
        self.assertEqual(j.comprobar(partida, f"creo que {menor['nombre']}"), "incorrecta")
        self.assertEqual(j.comprobar(partida, "ni idea"), "ignorar")
        self.assertIn("Fuente: INE", j.solucion(partida))


class TestVidaDelBot(unittest.TestCase):
    def test_no_publica_antes_de_la_hora(self):
        env = Entorno()
        env.vuelta(LUNES.replace(hour=8))
        self.assertEqual(env.cliente.publicados, [])

    def test_publica_un_juego_una_sola_vez(self):
        env = Entorno()
        env.vuelta(LUNES)
        env.vuelta(LUNES + timedelta(minutes=15))
        self.assertEqual(len(env.cliente.publicados), 1)
        self.assertIsNotNone(env.estado["partida"])
        self.assertIn("#EspañaVaciada", env.cliente.publicados[0]["texto"])

    def test_fallo_acierto_y_puntos(self):
        env = Entorno()
        env.vuelta(LUNES)
        partida = env.estado["partida"]
        juego = {j.id: j for j in env.juegos}[partida["juego"]]
        # buscamos una respuesta mala y otra buena para este juego
        malas, buenas = [], []
        for t in ("a", "b", "c"):
            r = juego.comprobar(partida, t)
            (buenas if r == "correcta" else malas if r == "incorrecta" else []).append(t)
        t0 = LUNES + timedelta(hours=1)
        env.responde("ana", malas[0], t0)
        env.responde("ana", buenas[0], t0)          # segundo intento de ana: no cuenta
        env.responde("luis", buenas[0], t0)
        env.vuelta(t0 + timedelta(minutes=5))
        textos = [p["texto"] for p in env.cliente.publicados]
        self.assertTrue(any("@ana" in t and "❌" in t for t in textos))
        solucion = next(x for x in textos if "¡Acierto de @luis!" in x)
        self.assertIn("¡Acierto de @luis!", solucion)
        self.assertIn("+10 puntos", solucion)
        self.assertIsNone(env.estado["partida"])
        self.assertEqual(env.estado["ranking"]["luis"]["total"], 10)
        self.assertNotIn("ana", env.estado["ranking"])
        publicado = next(p for p in env.cliente.publicados if "¡Acierto de @luis!" in p["texto"])
        self.assertEqual(publicado["responder_a"], partida["toot_id"])

    def test_mensaje_anterior_al_juego_no_cuenta(self):
        env = Entorno()
        env.responde("pepe", "a", LUNES - timedelta(days=1))
        env.vuelta(LUNES)
        self.assertIsNotNone(env.estado["partida"])
        self.assertEqual(len(env.cliente.publicados), 1)

    def test_caduca_a_los_7_dias_y_rota(self):
        env = Entorno()
        env.vuelta(LUNES)
        primero = env.estado["partida"]["juego"]
        env.vuelta(LUNES + timedelta(days=6, hours=23))
        self.assertEqual(env.estado["partida"]["juego"], primero)        # aún no
        cierre = LUNES + timedelta(days=7, minutes=5)
        env.vuelta(cierre)
        self.assertIn("Se acabó el tiempo", env.cliente.publicados[-2]["texto"])   # solución
        self.assertTrue(env.cliente.publicados[-1]["texto"].startswith("📖"))     # y su explicación
        self.assertIsNone(env.estado["partida"])
        env.vuelta(cierre + timedelta(minutes=30))                        # mismo día: nada
        self.assertIsNone(env.estado["partida"])
        env.vuelta(cierre + timedelta(days=1))                            # al día siguiente
        self.assertNotEqual(env.estado["partida"]["juego"], primero)      # ¡rotación!

    def test_rotacion_alterna_y_nuevo_juego_entra_solo(self):
        env = Entorno()
        secuencia = []
        ahora = LUNES
        for _ in range(4):
            env.vuelta(ahora)
            secuencia.append(env.estado["partida"]["juego"])
            ahora += timedelta(days=7, minutes=5)
            env.vuelta(ahora)           # caduca
            ahora += timedelta(days=1)
        self.assertEqual(secuencia[0], secuencia[2])
        self.assertEqual(secuencia[1], secuencia[3])
        self.assertNotEqual(secuencia[0], secuencia[1])

    def test_sin_datos_municipales_solo_sale_verdad_o_trola(self):
        env = Entorno(con_csv=False)
        ahora = LUNES
        for _ in range(3):
            env.vuelta(ahora)
            self.assertEqual(env.estado["partida"]["juego"], "verdad_o_trola")
            ahora += timedelta(days=7, minutes=5)
            env.vuelta(ahora)
            ahora += timedelta(days=1)

    def test_ranking_por_mencion(self):
        env = Entorno()
        almacen.sumar_puntos(env.estado, "ana", 20, LUNES)
        almacen.sumar_puntos(env.estado, "luis", 10, LUNES)
        env.vuelta(LUNES)
        env.responde("pepe", "@bot ranking", LUNES + timedelta(minutes=1))
        env.vuelta(LUNES + timedelta(minutes=5))
        respuesta = env.cliente.publicados[-1]["texto"]
        self.assertIn("1. ana: 20", respuesta)
        self.assertIn("2. luis: 10", respuesta)

    def test_estado_se_guarda_y_se_recupera(self):
        env = Entorno()
        env.vuelta(LUNES)
        ruta = Path(tempfile.mkdtemp()) / "estado.json"
        almacen.guardar(ruta, env.estado)
        otro = almacen.cargar(ruta)
        self.assertEqual(otro["partida"]["juego"], env.estado["partida"]["juego"])


class TestExplicaciones(unittest.TestCase):
    def test_se_publica_como_respuesta_a_la_solucion(self):
        env = Entorno(semilla=2)
        env.vuelta(LUNES)
        partida = env.estado["partida"]
        juego = {j.id: j for j in env.juegos}[partida["juego"]]
        buena = next(t for t in "abc" if juego.comprobar(partida, t) == "correcta")
        env.responde("luis", buena, LUNES + timedelta(hours=1))
        env.vuelta(LUNES + timedelta(hours=1, minutes=5))
        solucion, explicacion = env.cliente.publicados[-2], env.cliente.publicados[-1]
        self.assertIn("¡Acierto de @luis!", solucion["texto"])
        self.assertIn("Debajo, la explicación", solucion["texto"])
        self.assertTrue(explicacion["texto"].startswith("📖 PARA ENTENDERLO"))
        self.assertEqual(explicacion["responder_a"], solucion["id"])
        self.assertLessEqual(largo_mastodon(explicacion["texto"]), 1500)

    def test_tambien_cuando_se_acaba_el_tiempo(self):
        env = Entorno()
        env.vuelta(LUNES)
        env.vuelta(LUNES + timedelta(days=7, minutes=5))
        self.assertIn("Se acabó el tiempo", env.cliente.publicados[-2]["texto"])
        self.assertTrue(env.cliente.publicados[-1]["texto"].startswith("📖"))

    def test_si_falla_la_explicacion_se_reintenta_sin_repetir_la_solucion(self):
        env = Entorno()
        env.vuelta(LUNES)
        original = env.cliente.publicar
        llamadas = {"n": 0}

        def publicar_con_fallo(texto, visibilidad="public", responder_a=None):
            if texto.startswith("📖 PARA ENTENDERLO") and llamadas["n"] == 0:
                llamadas["n"] += 1
                raise RuntimeError("sin conexión")
            return original(texto, visibilidad, responder_a)

        env.cliente.publicar = publicar_con_fallo
        env.vuelta(LUNES + timedelta(days=7, minutes=5))            # caduca; la explicación falla
        self.assertIsNotNone(env.estado["explicacion_pendiente"])
        soluciones = [p for p in env.cliente.publicados if "Se acabó el tiempo" in p["texto"]]
        self.assertEqual(len(soluciones), 1)
        env.vuelta(LUNES + timedelta(days=7, minutes=20))           # siguiente vuelta: reintenta
        self.assertIsNone(env.estado["explicacion_pendiente"])
        soluciones = [p for p in env.cliente.publicados if "Se acabó el tiempo" in p["texto"]]
        self.assertEqual(len(soluciones), 1)                        # no se repite la solución
        self.assertTrue(env.cliente.publicados[-1]["texto"].startswith("📖"))
        self.assertEqual(env.cliente.publicados[-1]["responder_a"], soluciones[0]["id"])

    def test_un_juego_sin_explicacion_sigue_funcionando(self):
        env = Entorno()
        for j in env.juegos:
            j.explicacion = lambda partida, carpeta, limite=1500: None
        env.vuelta(LUNES)
        env.vuelta(LUNES + timedelta(days=7, minutes=5))
        self.assertNotIn("Debajo, la explicación", env.cliente.publicados[-1]["texto"])
        self.assertIsNone(env.estado["partida"])

    def test_mas_o_menos_usa_la_historia_del_pueblo(self):
        ctx = Contexto(LUNES, random.Random(4), carpeta_datos_con_csv(), {}, bot.cargar_ajustes())
        j = MasOMenos()
        p = j.nueva_partida(ctx)
        partida = {"datos": p["datos"]}
        texto = j.explicacion(partida, ctx.carpeta_datos, 1500)
        self.assertIn("📖 PARA ENTENDERLO", texto)
        self.assertIn("405.371", texto)
        # un pueblo con historia (hab_2000) debe mencionar su evolución
        con_historia = {"datos": {**p["datos"],
                        "a": {"nombre": "Pueblo Uno", "provincia": "X", "habitantes": 120,
                              "anio": "2025", "hab_2000": 240, "hab_2018": 118},
                        "b": {"nombre": "Pueblo Tres", "provincia": "X", "habitantes": 95,
                              "anio": "2025", "hab_2000": None, "hab_2018": None},
                        "mayor": "a"}}
        texto = j.explicacion(con_historia, ctx.carpeta_datos, 1500)
        self.assertIn("tenía 240 habitantes en 2000 y tiene 120 (-50 %)", texto)
        self.assertIn("la salida de personas", texto)        # pierde >20 %: explicación de pérdidas

    def test_mas_o_menos_sin_historia_no_inventa(self):
        ctx = Contexto(LUNES, random.Random(4), carpeta_datos_con_csv(), {}, bot.cargar_ajustes())
        j = MasOMenos()
        d = {"a": {"nombre": "A1", "provincia": "", "habitantes": 100, "anio": "2025", "hab_2000": None, "hab_2018": None},
             "b": {"nombre": "B1", "provincia": "", "habitantes": 80, "anio": "2025", "hab_2000": None, "hab_2018": None},
             "mayor": "a", "concepto": "nucleo"}
        texto = j.explicacion({"datos": d}, ctx.carpeta_datos, 1500)
        self.assertNotIn("en 2000", texto)
        self.assertIn("conviene mirar varios años", texto)

    def test_glosario_completo_y_compuesto(self):
        from juegos.explicaciones import cargar_glosario, componer
        datos = RAIZ / "datos"
        glosario = cargar_glosario(datos)
        for clave, ficha in glosario.items():
            self.assertTrue(ficha["termino"] and ficha["definicion"] and ficha["fuente"], clave)
        # si no cabe, se quita el concepto y luego se recorta, pero siempre queda el enlace
        largo = "Frase número uno. " * 200
        texto = componer("Breve.", largo, "padron", "https://www.ine.es/x", datos, limite=600)
        self.assertLessEqual(largo_mastodon(texto), 600)
        self.assertIn("🧭 Compruébalo tú: https://www.ine.es/x", texto)


class TestActualizarDatos(unittest.TestCase):
    """Con un JSON inventado que imita el formato esperado del INE (no el real)."""

    def test_extraer(self):
        import actualizar_datos as ad
        series = [
            {"Nombre": "Abla. Almería. Total. Habitantes.",
             "Data": [{"Fecha": 1, "Anyo": 2024, "Valor": 1300.0}, {"Fecha": 2, "Anyo": 2025, "Valor": 1310.0}]},
            {"Nombre": "Abla. Almería. Hombres. Habitantes.", "Data": [{"Fecha": 2, "Anyo": 2025, "Valor": 650.0}]},
            {"Nombre": "Sin datos. Soria. Total. Habitantes.", "Data": [{"Fecha": 2, "Anyo": 2025, "Valor": None}]},
        ]
        filas = ad.extraer(series)
        self.assertEqual(filas, [{"municipio": "Abla", "provincia": "Almería",
                                  "habitantes": 1310, "anio": 2025, "hab_2000": "", "hab_2018": ""}])

    def test_extraer_con_historia(self):
        import actualizar_datos as ad
        series = [{"Nombre": "Abla. Almería. Total. Habitantes.",
                   "Data": [{"Fecha": 1, "Anyo": 2000, "Valor": 1500.0}, {"Fecha": 2, "Anyo": 2018, "Valor": 1300.0},
                            {"Fecha": 3, "Anyo": 2025, "Valor": 1310.0}]}]
        fila = ad.extraer(series)[0]
        self.assertEqual((fila["hab_2000"], fila["hab_2018"], fila["habitantes"]), (1500, 1300, 1310))


if __name__ == "__main__":
    unittest.main()
