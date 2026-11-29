"""Where the API keys live: the credential manager of the operating system.

Keys are stored per provider ('gemini' and 'anthropic'). They are never written
to the database, to a file of the application or to the repository, and no
endpoint returns them.
"""

from __future__ import annotations

import contextlib
import os
from typing import Protocol

SERVICE = "cockpit-tr"
PROVIDERS = ("gemini", "anthropic")
ACCOUNTS = {
    "gemini": "gemini-api-key",
    "anthropic": "anthropic-api-key",
}
ENV_VARS = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
}
ENV_VAR = "GEMINI_API_KEY"
ACCOUNT = ACCOUNTS["gemini"]


class KeyStore(Protocol):
    def get(self, provider: str = "gemini") -> str | None: ...
    def set(self, key: str, provider: str = "gemini") -> None: ...
    def delete(self, provider: str = "gemini") -> None: ...


class KeyStoreError(RuntimeError):
    """The credential manager is not usable on this machine."""


class SystemKeyStore:
    """Windows Credential Manager (or the equivalent elsewhere), through keyring."""

    def get(self, provider: str = "gemini") -> str | None:
        account = ACCOUNTS.get(provider)
        if not account:
            return None
        try:
            import keyring

            return keyring.get_password(SERVICE, account) or None
        except Exception:  # no usable backend: behave as if nothing was stored
            return None

    def set(self, key: str, provider: str = "gemini") -> None:
        account = ACCOUNTS.get(provider)
        if not account:
            raise ValueError("Fournisseur d'API inconnu.")
        try:
            import keyring

            keyring.set_password(SERVICE, account, key)
        except Exception as exc:
            raise KeyStoreError(
                "Le gestionnaire d'identifiants du système n'est pas disponible."
            ) from exc

    def delete(self, provider: str = "gemini") -> None:
        account = ACCOUNTS.get(provider)
        if not account:
            return
        try:
            import keyring

            with contextlib.suppress(Exception):
                keyring.delete_password(SERVICE, account)
        except Exception:  # nothing stored, or no backend: nothing to remove
            return


def infer_provider(key: str) -> str:
    return "anthropic" if key.strip().startswith("sk-ant-") else "gemini"


def check_format(key: str, provider: str | None = None) -> str:
    key = key.strip()
    if len(key) < 20 or any(c.isspace() for c in key):
        raise ValueError("Clé d'API invalide (trop courte ou contient des espaces).")
    if provider == "gemini":
        if not (key.startswith("AIza") or key.startswith("AQ.")):
            raise ValueError("Cette valeur ne ressemble pas à une clé Gemini (AIza… ou AQ.…).")
        return key
    if provider == "anthropic":
        if not key.startswith("sk-ant-"):
            raise ValueError("Cette valeur ne ressemble pas à une clé Anthropic (sk-ant-…).")
        return key
    if not (key.startswith("AIza") or key.startswith("AQ.") or key.startswith("sk-ant-")):
        raise ValueError(
            "Cette valeur ne ressemble pas à une clé Gemini (AIza… / AQ.…) ou Anthropic (sk-ant-…)."
        )
    return key


def resolve(store: KeyStore, provider: str = "gemini") -> tuple[str | None, str | None]:
    """The key and where it comes from ('coffre' or 'environnement')."""
    stored = store.get(provider)
    if stored:
        return stored, "coffre"
    for var in ENV_VARS.get(provider, ()):
        env = os.environ.get(var, "").strip()
        if env:
            return env, "environnement"
    return None, None


def sources(store: KeyStore) -> dict[str, str | None]:
    """Source ('coffre', 'environnement', or None) for each supported provider."""
    return {provider: resolve(store, provider)[1] for provider in PROVIDERS}
