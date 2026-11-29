"""The language model behind the assistant, behind a small interface.

The rest of the code only needs one thing: send a conversation, get text as it
comes, then the complete reply. Tests plug a scripted model in the same place.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

# Dollars per million tokens: input, output, cache write, cache read.
# Estimates only; the provider's invoice remains the reference.
MODELS: dict[str, dict] = {
    "gemini-4-hydrogen": {
        "label": "Gemini 4 Hydrogen",
        "provider": "gemini",
        "prices": (1.5, 7.5, 1.875, 0.075),
    },
    "gemini-4-neon": {
        "label": "Gemini 4 Neon",
        "provider": "gemini",
        "prices": (3, 15, 3.75, 0.15),
    },
    "gemini-2.5-flash": {
        "label": "Gemini 2.5 Flash",
        "provider": "gemini",
        "prices": (0.3, 2.5, 0.3, 0.03),
    },
    "claude-sonnet-5-5": {
        "label": "Sonnet 5.5",
        "provider": "anthropic",
        "prices": (2, 10, 2.5, 0.2),
    },
    "claude-haiku-4-5-20251001": {
        "label": "Haiku 4.5",
        "provider": "anthropic",
        "prices": (1, 5, 1.25, 0.1),
    },
    "claude-opus-5-5": {
        "label": "Opus 5.5",
        "provider": "anthropic",
        "prices": (4, 20, 5, 0.2),
    },
}
DEFAULT_MODEL = "gemini-4-hydrogen"
WEB_SEARCH_PRICE = Decimal("0.01")  # dollars per search
WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search", "max_uses": 5}
MILLION = Decimal(1_000_000)
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


def provider_of(model: str) -> str:
    spec = MODELS.get(model)
    if spec and "provider" in spec:
        return str(spec["provider"])
    return "gemini" if model.startswith("gemini-") else "anthropic"


@dataclass
class Usage:
    input_tokens: int = 0  # not counting what was read from or written to the cache
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_searches: int = 0


def cost(model: str, usage: Usage) -> Decimal:
    """Estimated cost of one call, in dollars."""
    spec = MODELS.get(model)
    if spec is None:
        return Decimal(0)
    price_in, price_out, price_write, price_read = (Decimal(str(p)) for p in spec["prices"])
    tokens = (
        usage.input_tokens * price_in
        + usage.output_tokens * price_out
        + usage.cache_write_tokens * price_write
        + usage.cache_read_tokens * price_read
    ) / MILLION
    return tokens + usage.web_searches * WEB_SEARCH_PRICE


@dataclass
class Reply:
    content: list[dict]  # content blocks, to be sent back unchanged on the next call
    stop_reason: str
    usage: Usage


class LLMError(Exception):
    """The call failed. `kind`: 'cle', 'quota', 'reseau', 'requete', 'service'."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class LLM(Protocol):
    def stream(
        self,
        *,
        api_key: str,
        model: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[str | Reply]:
        """Yield the text as it is written, then the complete reply, once."""


class AnthropicLLM:
    retries = 2  # the SDK waits and tries again on overload or a dropped connection

    def __init__(self, http_client: object | None = None):
        self._http_client = http_client  # tests plug a canned transport in here

    def stream(
        self,
        *,
        api_key: str,
        model: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[str | Reply]:
        import anthropic

        client = anthropic.Anthropic(
            api_key=api_key,
            max_retries=self.retries,
            timeout=180.0,
            http_client=self._http_client,
        )
        try:
            with client.messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                tools=tools,
                # The fixed part (instructions, tools) and the conversation so far are
                # re-read from the cache at a tenth of the price on the next call.
                cache_control={"type": "ephemeral"},
            ) as stream:
                for event in stream:
                    if event.type == "content_block_delta" and event.delta.type == "text_delta":
                        yield event.delta.text
                message = stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise LLMError(
                "cle", "La clé d'API a été refusée. La vérifier ou la remplacer."
            ) from exc
        except anthropic.PermissionDeniedError as exc:
            raise LLMError("cle", f"Accès refusé par l'API : {_detail(exc)}") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError(
                "quota", "Limite de débit ou de dépense atteinte côté API. Réessayer plus tard."
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("reseau", "L'API est injoignable. Vérifier la connexion.") from exc
        except anthropic.BadRequestError as exc:
            raise LLMError("requete", f"Requête refusée par l'API : {_detail(exc)}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError("service", f"Erreur de l'API ({exc.status_code}). Réessayer.") from exc

        usage = message.usage
        searches = getattr(getattr(usage, "server_tool_use", None), "web_search_requests", 0)
        yield Reply(
            content=[block.model_dump(mode="json", exclude_none=True) for block in message.content],
            stop_reason=message.stop_reason or "end_turn",
            usage=Usage(
                input_tokens=usage.input_tokens or 0,
                output_tokens=usage.output_tokens or 0,
                cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
                cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
                web_searches=searches or 0,
            ),
        )


class GeminiLLM:
    """Google Gemini API over REST + SSE, matching the same LLM protocol."""

    def __init__(self, http_client: object | None = None, base_url: str = GEMINI_BASE_URL):
        self._http_client = http_client
        self._base_url = base_url.rstrip("/")

    def stream(
        self,
        *,
        api_key: str,
        model: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[str | Reply]:
        import httpx2 as httpx

        payload = _gemini_payload(system, messages, tools, max_tokens)
        url = f"{self._base_url}/models/{model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": api_key, "content-type": "application/json"}

        text_parts: list[str] = []
        tool_calls: list[dict] = []
        web_queries: list[str] = []
        finish_reason = ""
        usage = Usage()

        client = self._http_client or httpx.Client(timeout=180.0)
        owns_client = self._http_client is None
        try:
            with client.stream("POST", url, headers=headers, json=payload) as response:
                if response.status_code >= 400:
                    body_bytes = response.read()
                    raise _gemini_http_error(response.status_code, body_bytes)
                for line in response.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    chunk = json.loads(raw)
                    for piece in _gemini_chunk_text(chunk):
                        text_parts.append(piece)
                        yield piece
                    tool_calls.extend(_gemini_chunk_tools(chunk))
                    web_queries.extend(_gemini_chunk_queries(chunk))
                    finish_reason = _gemini_finish_reason(chunk) or finish_reason
                    usage = _gemini_usage(chunk, usage)
        except LLMError:
            raise
        except httpx.TransportError as exc:
            raise LLMError(
                "reseau", "L'API Gemini est injoignable. Vérifier la connexion."
            ) from exc
        finally:
            if owns_client:
                client.close()

        usage.web_searches = len(web_queries)
        content: list[dict] = []
        full_text = "".join(text_parts)
        if full_text:
            content.append({"type": "text", "text": full_text})
        for query in web_queries:
            content.append(
                {"type": "server_tool_use", "name": "web_search", "input": {"query": query}}
            )
        content.extend(tool_calls)

        if tool_calls:
            stop_reason = "tool_use"
        elif finish_reason == "MAX_TOKENS":
            stop_reason = "max_tokens"
        else:
            stop_reason = "end_turn"

        yield Reply(content=content, stop_reason=stop_reason, usage=usage)


class RouterLLM:
    """Routes each call to Gemini or Anthropic according to the chosen model."""

    def __init__(
        self,
        gemini: LLM | None = None,
        anthropic_llm: LLM | None = None,
    ):
        self._gemini = gemini or GeminiLLM()
        self._anthropic = anthropic_llm or AnthropicLLM()

    def stream(
        self,
        *,
        api_key: str,
        model: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[str | Reply]:
        target = self._gemini if provider_of(model) == "gemini" else self._anthropic
        yield from target.stream(
            api_key=api_key,
            model=model,
            system=system,
            messages=messages,
            tools=tools,
            max_tokens=max_tokens,
        )


def _strip_additional_properties(schema: object) -> object:
    if isinstance(schema, dict):
        return {
            k: _strip_additional_properties(v)
            for k, v in schema.items()
            if k != "additionalProperties"
        }
    if isinstance(schema, list):
        return [_strip_additional_properties(item) for item in schema]
    return schema


def _gemini_payload(
    system: list[dict],
    messages: list[dict],
    tools: list[dict],
    max_tokens: int,
) -> dict:
    payload: dict = {
        "contents": _gemini_contents(messages),
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    sys_parts = [{"text": b["text"]} for b in system if b.get("text")]
    if sys_parts:
        payload["systemInstruction"] = {"parts": sys_parts}

    declarations = []
    use_search = False
    for tool in tools:
        if tool.get("type") == WEB_SEARCH_TOOL["type"]:
            use_search = True
            continue
        decl: dict = {"name": tool["name"], "description": tool.get("description", "")}
        schema = tool.get("input_schema") or {}
        if schema.get("properties"):
            decl["parameters"] = _strip_additional_properties(schema)
        declarations.append(decl)

    gemini_tools: list[dict] = []
    if declarations:
        gemini_tools.append({"functionDeclarations": declarations})
    if use_search:
        gemini_tools.append({"google_search": {}})
    if gemini_tools:
        payload["tools"] = gemini_tools
    if declarations and use_search:
        # Exigé par l'API pour combiner outil intégré (google_search) et
        # appels de fonctions dans une même requête.
        payload["toolConfig"] = {"includeServerSideToolInvocations": True}
    return payload


def _gemini_contents(messages: list[dict]) -> list[dict]:
    contents: list[dict] = []
    tool_names: dict[str, str] = {}
    for msg in messages:
        role = "model" if msg["role"] == "assistant" else "user"
        parts: list[dict] = []
        for block in msg.get("content", []):
            btype = block.get("type")
            if btype == "text" and block.get("text"):
                parts.append({"text": block["text"]})
            elif btype == "tool_use":
                tool_names[block["id"]] = block["name"]
                part: dict = {
                    "functionCall": {
                        "name": block["name"],
                        "args": block.get("input") or {},
                    }
                }
                if block.get("id"):
                    part["functionCall"]["id"] = block["id"]
                if block.get("thought_signature"):
                    part["thoughtSignature"] = block["thought_signature"]
                parts.append(part)
            elif btype == "tool_result":
                tid = block.get("tool_use_id", "")
                name = tool_names.get(tid, "tool")
                resp: dict = {"output": block.get("content", "")}
                if block.get("is_error"):
                    resp["is_error"] = True
                fr: dict = {"name": name, "response": resp}
                if tid:
                    fr["id"] = tid
                parts.append({"functionResponse": fr})
        if parts:
            contents.append({"role": role, "parts": parts})
    return contents


def _gemini_chunk_text(chunk: dict) -> list[str]:
    out: list[str] = []
    for cand in chunk.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            if part.get("thought"):
                continue
            if "text" in part and part["text"]:
                out.append(part["text"])
    return out


def _gemini_chunk_tools(chunk: dict) -> list[dict]:
    out: list[dict] = []
    for cand in chunk.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            fc = part.get("functionCall")
            if not fc:
                continue
            block: dict = {
                "type": "tool_use",
                "id": fc.get("id") or f"call_{uuid4().hex[:12]}",
                "name": fc["name"],
                "input": fc.get("args") or {},
            }
            if part.get("thoughtSignature"):
                block["thought_signature"] = part["thoughtSignature"]
            out.append(block)
    return out


def _gemini_chunk_queries(chunk: dict) -> list[str]:
    queries: list[str] = []
    for cand in chunk.get("candidates", []):
        gm = cand.get("groundingMetadata") or {}
        for q in gm.get("webSearchQueries", []):
            if q:
                queries.append(str(q))
    return queries


def _gemini_finish_reason(chunk: dict) -> str:
    for cand in chunk.get("candidates", []):
        if cand.get("finishReason"):
            return str(cand["finishReason"])
    return ""


def _gemini_usage(chunk: dict, current: Usage) -> Usage:
    meta = chunk.get("usageMetadata")
    if not isinstance(meta, dict):
        return current
    prompt = int(meta.get("promptTokenCount") or 0)
    cached = int(meta.get("cachedContentTokenCount") or 0)
    output = int(meta.get("candidatesTokenCount") or 0)
    return Usage(
        input_tokens=max(0, prompt - cached),
        output_tokens=output,
        cache_read_tokens=cached,
        cache_write_tokens=0,
        web_searches=current.web_searches,
    )


def _gemini_http_error(status: int, body_bytes: bytes) -> LLMError:
    message = ""
    try:
        data = json.loads(body_bytes.decode("utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            message = str(data["error"].get("message") or "")
    except Exception:
        message = ""
    if status in (401, 403):
        return LLMError("cle", "La clé d'API Gemini a été refusée. La vérifier ou la remplacer.")
    if status == 429:
        return LLMError(
            "quota", "Limite de débit ou de crédit atteinte côté Gemini. Réessayer plus tard."
        )
    if status == 400:
        if "API key" in message or "API_KEY_INVALID" in message:
            return LLMError("cle", "La clé d'API Gemini est invalide. La vérifier ou la remplacer.")
        return LLMError("requete", f"Requête refusée par l'API : {message or status}")
    return LLMError("service", f"Erreur de l'API Gemini ({status}). Réessayer.")


def _detail(exc: Exception) -> str:
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])
    return str(exc)
