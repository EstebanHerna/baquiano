"""Verificador de sitio oficial.

Antes de explicar una pagina, Baquiano confirma que el enlace pertenece a un
dominio oficial. Si no, lo advierte: es una defensa contra el fraude.
"""

from urllib.parse import urlparse

SUFIJOS_OFICIALES = (".gov.co",)

# Dominios oficiales o de entidades que prestan servicios publicos y que no
# terminan en .gov.co. Ampliar solo con dominios verificados por el equipo.
DOMINIOS_PERMITIDOS = {
    "gov.co",
    "registraduria.gov.co",
    "sisben.gov.co",
    "adres.gov.co",
    "funcionpublica.gov.co",
    "datos.gov.co",
    "migracioncolombia.gov.co",
    "policia.gov.co",
    "bogota.gov.co",
}


class DominioNoOficial(ValueError):
    pass


def host_de(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise DominioNoOficial("Solo se aceptan enlaces https")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise DominioNoOficial("Enlace sin dominio")
    return host


def es_oficial(url: str) -> bool:
    try:
        host = host_de(url)
    except DominioNoOficial:
        return False
    if host in DOMINIOS_PERMITIDOS:
        return True
    if any(host == s.lstrip(".") or host.endswith(s) for s in SUFIJOS_OFICIALES):
        return True
    return any(host.endswith("." + d) for d in DOMINIOS_PERMITIDOS)
