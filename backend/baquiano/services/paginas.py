"""Lectura respetuosa de paginas publicas oficiales para la Guia de pagina.

Reglas: solo dominios oficiales, solo HTTPS, sin cookies ni sesion, sin enviar
formularios, respeta robots.txt, se identifica como BaquianoBot y limita el
tamano. La guia resultante se guarda en cache por URL durante 24 horas.
"""

from __future__ import annotations

import time
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from baquiano.domain.dominios import DominioNoOficial, es_oficial

USER_AGENT = "BaquianoBot/1.0 (+https://github.com/EstebanHerna/baquiano)"
MAX_BYTES = 1_500_000
TIMEOUT = 8

_ultimo_por_host: dict[str, float] = {}


class NoLegible(Exception):
    pass


class _Extractor(HTMLParser):
    """Texto visible + elementos interactivos (botones, enlaces, campos)."""

    IGNORAR = {"script", "style", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []
        self.interactivos: list[str] = []
        self._pila: list[str] = []

    def handle_starttag(self, tag, attrs):
        self._pila.append(tag)
        a = dict(attrs)
        if tag == "input" and a.get("type") not in ("hidden",):
            etiqueta = a.get("aria-label") or a.get("placeholder") or a.get("name") or ""
            self.interactivos.append(f"[campo {a.get('type', 'texto')}] {etiqueta}".strip())
        elif tag == "select":
            self.interactivos.append(f"[lista] {a.get('aria-label') or a.get('name') or ''}".strip())
        elif tag == "textarea":
            self.interactivos.append(f"[texto largo] {a.get('aria-label') or a.get('name') or ''}".strip())
        elif tag in ("button",) or (tag == "input" and a.get("type") == "submit"):
            self.interactivos.append(f"[boton] {a.get('aria-label') or a.get('value') or ''}".strip())

    def handle_endtag(self, tag):
        if self._pila and self._pila[-1] == tag:
            self._pila.pop()

    def handle_data(self, data):
        if any(t in self.IGNORAR for t in self._pila):
            return
        texto = " ".join(data.split())
        if texto:
            if self._pila and self._pila[-1] in ("button", "a", "label", "h1", "h2", "h3"):
                self.partes.append(f"<{self._pila[-1]}> {texto}")
            else:
                self.partes.append(texto)


def _robots_permite(url: str) -> bool:
    p = urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        req = urllib.request.Request(rp.url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            rp.parse(r.read(200_000).decode("utf-8", "ignore").splitlines())
    except Exception:
        return True  # sin robots.txt accesible se asume permitido, como hacen los buscadores
    return rp.can_fetch(USER_AGENT, url)


def _esperar_turno(host: str) -> None:
    ultimo = _ultimo_por_host.get(host, 0)
    espera = 1.0 - (time.time() - ultimo)
    if espera > 0:
        time.sleep(espera)
    _ultimo_por_host[host] = time.time()


def leer_pagina(url: str) -> dict[str, str]:
    if not es_oficial(url):
        raise DominioNoOficial("El enlace no pertenece a un dominio oficial")
    if not _robots_permite(url):
        raise NoLegible("El sitio no permite lectura automatica de esta pagina")
    host = urlparse(url).hostname or ""
    _esperar_turno(host)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            final = r.geturl()
            if not es_oficial(final):
                raise DominioNoOficial("La pagina redirige a un dominio no oficial")
            if "text/html" not in r.headers.get("Content-Type", ""):
                raise NoLegible("El enlace no es una pagina web")
            crudo = r.read(MAX_BYTES)
    except (DominioNoOficial, NoLegible):
        raise
    except Exception as e:
        raise NoLegible("No se pudo leer la pagina") from e

    ex = _Extractor()
    ex.feed(crudo.decode("utf-8", "ignore"))
    texto = "\n".join(ex.partes)[:12000]
    if len(texto) < 200:
        raise NoLegible("La pagina carga su contenido con JavaScript; usa una captura de pantalla")
    return {"url": final, "texto": texto, "interactivos": "\n".join(ex.interactivos[:80])}
