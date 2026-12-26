"""Conexión con Mastodon (y un Mastodon de mentira para probar sin publicar nada)."""
import html
import re
from datetime import datetime

import requests


def limpiar_html(contenido):
    contenido = re.sub(r"<br\s*/?>|</p>", " ", contenido)
    contenido = re.sub(r"<[^>]+>", "", contenido)
    return html.unescape(contenido).strip()


def a_fecha(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


class ClienteMastodon:
    def __init__(self, url, token):
        self.url = url.rstrip("/")
        self.sesion = requests.Session()
        self.sesion.headers["Authorization"] = f"Bearer {token}"
        self.yo = self._get("/api/v1/accounts/verify_credentials").json()["acct"]

    def _get(self, ruta, **params):
        r = self.sesion.get(self.url + ruta, params=params, timeout=30)
        r.raise_for_status()
        return r

    def publicar(self, texto, visibilidad="public", responder_a=None):
        datos = {"status": texto, "visibility": visibilidad}
        if responder_a:
            datos["in_reply_to_id"] = responder_a
        r = self.sesion.post(self.url + "/api/v1/statuses", data=datos, timeout=30)
        r.raise_for_status()
        return r.json()["id"]

    def ultima_notificacion_id(self):
        lista = self._get("/api/v1/notifications", limit=1).json()
        return lista[0]["id"] if lista else None

    def menciones(self, desde_id):
        """Menciones nuevas, de la más antigua a la más reciente."""
        resultado = []
        puntero = desde_id
        for _ in range(5):                       # máximo 5 páginas por ejecución
            lista = self._get("/api/v1/notifications", limit=40, min_id=puntero,
                              **{"types[]": "mention"}).json()
            if not lista:
                break
            lista.sort(key=lambda n: int(n["id"]))
            for n in lista:
                st = n.get("status")
                if st and n["account"]["acct"] != self.yo:
                    resultado.append({
                        "notif_id": n["id"],
                        "acct": n["account"]["acct"],
                        "texto": limpiar_html(st["content"]),
                        "creado": a_fecha(st["created_at"]),
                        "status_id": st["id"],
                    })
            puntero = lista[-1]["id"]
            if len(lista) < 40:
                break
        return resultado


class ClienteSimulado:
    """Imita a Mastodon: no publica nada, lo enseña por pantalla."""

    def __init__(self, siguiente_id=1000, mostrar=True):
        self.yo = "bot"
        self.siguiente_id = siguiente_id
        self.publicados = []        # lo que "se ha publicado"
        self.pendientes = []        # menciones por entregar
        self.mostrar = mostrar

    def publicar(self, texto, visibilidad="public", responder_a=None):
        self.siguiente_id += 1
        self.publicados.append({"id": str(self.siguiente_id), "texto": texto,
                                "visibilidad": visibilidad, "responder_a": responder_a})
        if self.mostrar:
            print(f"\n--- TOOT [{visibilidad}]"
                  + (f" (respuesta a {responder_a})" if responder_a else "")
                  + f" · {len(texto)} caracteres ---\n{texto}\n")
        return str(self.siguiente_id)

    def ultima_notificacion_id(self):
        return None

    def anadir_mencion(self, acct, texto, creado):
        self.siguiente_id += 1
        self.pendientes.append({"notif_id": str(self.siguiente_id), "acct": acct,
                                "texto": texto, "creado": creado,
                                "status_id": str(self.siguiente_id)})

    def menciones(self, desde_id):
        desde = int(desde_id or 0)
        nuevas = [m for m in self.pendientes if int(m["notif_id"]) > desde]
        return sorted(nuevas, key=lambda m: int(m["notif_id"]))
