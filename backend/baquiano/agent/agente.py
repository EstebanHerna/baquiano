"""Un turno del agente Baquiano.

Flujo: Guardrail sobre la entrada (us-east-2) -> agente Strands con Nova Lite
(us-east-1) y herramientas -> Guardrail sobre la salida -> respuesta + propuestas.
La memoria larga es el expediente; la conversacion corta la manda el cliente
(ultimos mensajes) y se recorta aqui.
"""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from typing import Any

from strands import Agent
from strands.agent.conversation_manager import SlidingWindowConversationManager
from strands.models.bedrock import BedrockModel

from baquiano import config
from baquiano.agent import herramientas
from baquiano.agent.prompt import SISTEMA, contexto_expediente
from baquiano.repo import dynamo
from baquiano.services import guardrail

MAX_HISTORIAL = 8
_BOGOTA = ZoneInfo("America/Bogota")


def _modelo() -> BedrockModel:
    return BedrockModel(
        model_id=config.MODELO_AGENTE,
        region_name=config.BEDROCK_RUNTIME_REGION,
        temperature=0.2,
        max_tokens=700,
        streaming=False,
    )


def _historial(mensajes: list[dict[str, str]]) -> list[dict[str, Any]]:
    limpio = []
    for m in mensajes[-MAX_HISTORIAL:]:
        rol = "assistant" if m.get("rol") == "agente" else "user"
        texto = str(m.get("texto", ""))[:2000]
        if texto:
            if limpio and limpio[-1]["role"] == rol:
                limpio[-1]["content"][0]["text"] += "\n" + texto
            else:
                limpio.append({"role": rol, "content": [{"text": texto}]})
    # Bedrock exige que la conversacion empiece por el usuario.
    while limpio and limpio[0]["role"] != "user":
        limpio.pop(0)
    # El mensaje actual se agrega aparte; el historial debe terminar en el agente.
    while limpio and limpio[-1]["role"] != "assistant":
        limpio.pop()
    return limpio


_PENSAMIENTO = re.compile(r"<thinking>.*?</thinking>", re.DOTALL | re.IGNORECASE)


def limpiar_respuesta(texto: str) -> str:
    """Nova puede devolver su razonamiento entre etiquetas <thinking>; la persona no debe verlo."""
    texto = _PENSAMIENTO.sub("", texto)
    texto = re.sub(r"</?(thinking|response)>", "", texto, flags=re.IGNORECASE)
    return texto.strip()


def turno(user_id: str | None, exp_id: str | None, mensaje: str, historial: list[dict[str, str]]) -> dict[str, Any]:
    entrada = guardrail.aplicar(mensaje, "INPUT")
    if entrada.bloqueado:
        return {"respuesta": entrada.texto, "propuestas": [], "expId": exp_id}

    perfil: dict[str, Any] = {"idioma": "es", "accesibilidad": []}
    exp = ficha = None
    if user_id:
        repo = dynamo.Repo(user_id)
        perfil = repo.perfil()
        if exp_id:
            exp = repo.obtener_expediente(exp_id)
            ficha = dynamo.ficha_tramite(exp["tramiteId"])
            repo.tocar(exp_id)

    ctx = herramientas.Contexto(user_id=user_id, exp_id=exp_id)
    agente = Agent(
        model=_modelo(),
        system_prompt=(
            SISTEMA
            + f"\n\nFecha y hora actual en Bogotá: {datetime.now(_BOGOTA).strftime('%Y-%m-%d %H:%M')}. "
            "Los recordatorios deben programarse para una fecha y hora futura."
            + "\n\nCONTEXTO ACTUAL:\n"
            + contexto_expediente(exp, ficha, perfil, invitado=user_id is None)
        ),
        tools=herramientas.construir(ctx, con_enlace="http" in entrada.texto.lower()),
        messages=_historial(historial),
        conversation_manager=SlidingWindowConversationManager(window_size=20),
        callback_handler=None,
    )
    resultado = agente(entrada.texto)
    salida = guardrail.aplicar(limpiar_respuesta(str(resultado)), "OUTPUT")
    return {
        "respuesta": salida.texto,
        "propuestas": ctx.propuestas,
        "expId": ctx.exp_id,
        "expedienteCreado": ctx.expediente_creado,
        "anonimizado": entrada.anonimizado,
    }
