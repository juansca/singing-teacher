"""Cliente del modelo. El profesor depende de esta interfaz mínima, no del SDK."""
from __future__ import annotations

import logging
from typing import Any, Optional, Protocol

import anthropic

from ..config import Settings

log = logging.getLogger("vocalcoach.llm")


class TeacherUnavailable(Exception):
    """El modelo no pudo responder; el llamador puede pasar al profesor básico."""


class LLMClient(Protocol):
    def create(self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], output_schema: dict[str, Any], effort: Optional[str] = None) -> Any:
        """Devuelve un mensaje con ``.content`` (bloques) y ``.stop_reason``."""


class AnthropicLLM:
    def __init__(self, settings: Settings):
        self.settings = settings
        # Sin argumentos: toma ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN o un perfil de `ant auth login`.
        self.client = anthropic.Anthropic()
        self.use_fallback = settings.llm_refusal_fallback

    def create(self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], output_schema: dict[str, Any], effort: Optional[str] = None) -> Any:
        s = self.settings
        kwargs: dict[str, Any] = dict(
            model=s.llm_model,
            max_tokens=16000,
            # El prompt de sistema y las herramientas no cambian entre turnos: se cachean.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            tools=tools,
            # Caché automática del resto: cada ronda de herramientas reutiliza lo ya enviado en la anterior.
            cache_control={"type": "ephemeral"},
            # El razonamiento adaptativo viene activado por defecto; la profundidad se regula con effort.
            output_config={"effort": effort or s.llm_effort, "format": {"type": "json_schema", "schema": output_schema}},
        )
        try:
            resp = None
            if self.use_fallback:
                # Si un clasificador de seguridad rechaza el pedido, la API lo reintenta en otro modelo.
                try:
                    resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
                except anthropic.BadRequestError as e:
                    # Modelos o plataformas que no aceptan el parámetro: se sigue sin él.
                    log.warning("La API no aceptó 'fallbacks' (%s); se desactiva para esta ejecución.", e.message)
                    self.use_fallback = False
            if resp is None:
                resp = self.client.messages.create(**kwargs)
        except anthropic.AuthenticationError as e:
            raise TeacherUnavailable("la credencial de Anthropic no es válida") from e
        except anthropic.PermissionDeniedError as e:
            raise TeacherUnavailable("la credencial no tiene permiso para usar este modelo") from e
        except anthropic.NotFoundError as e:
            raise TeacherUnavailable(f"el modelo '{s.llm_model}' no existe o no está disponible") from e
        except anthropic.RateLimitError as e:
            raise TeacherUnavailable("se alcanzó el límite de uso de la API; probá en un momento") from e
        except anthropic.BadRequestError as e:
            log.error("Pedido rechazado por la API: %s", e)
            raise TeacherUnavailable(f"la API rechazó el pedido ({e.message})") from e
        except anthropic.APIStatusError as e:
            raise TeacherUnavailable(f"error del servicio de Anthropic ({e.status_code})") from e
        except anthropic.APIConnectionError as e:
            raise TeacherUnavailable("no hay conexión con la API de Anthropic") from e
        u = resp.usage
        log.info("LLM %s stop=%s in=%s out=%s cache_read=%s", resp.model, resp.stop_reason, u.input_tokens, u.output_tokens, getattr(u, "cache_read_input_tokens", None))
        return resp
