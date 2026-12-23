"""Config flow for Rustatio."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from homeassistant.helpers.selector import (
    BooleanSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    RustatioApi,
    RustatioApiError,
    RustatioAuthError,
    RustatioConnectionError,
)
from .const import CONF_BASE_URL, CONF_TOKEN, DEFAULT_BASE_URL, DOMAIN

_LOGGER = logging.getLogger(__name__)
CONF_CLEAR_TOKEN = "clear_token"


class RustatioConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle Rustatio configuration."""

    VERSION = 1
    _discovered_url: str

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Configure a Rustatio server."""
        errors: dict[str, str] = {}
        base_url = DEFAULT_BASE_URL

        if user_input is not None:
            if (normalized := _normalize_url(user_input[CONF_BASE_URL])) is None:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                base_url = normalized
                if self._is_duplicate(base_url):
                    return self.async_abort(reason="already_configured")
                data = {CONF_BASE_URL: base_url, CONF_TOKEN: _token(user_input)}
                if (error := await self._async_validate(data)) is None:
                    if self._is_duplicate(base_url):
                        return self.async_abort(reason="already_configured")
                    return self.async_create_entry(title="Rustatio", data=data)
                errors["base"] = error

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(base_url),
            errors=errors,
        )

    async def async_step_hassio(
        self,
        discovery_info: HassioServiceInfo,
    ) -> ConfigFlowResult:
        """Handle discovery from the Rustatio Home Assistant App."""
        host = discovery_info.config.get("host")
        port = discovery_info.config.get("port")

        if not isinstance(host, str) or not host or type(port) not in (int, str):
            return self.async_abort(reason="invalid_discovery_info")

        if (
            any(char in host for char in "/?#@\\")
            or not str(port).isascii()
            or not str(port).isdecimal()
        ):
            return self.async_abort(reason="invalid_discovery_info")
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        base_url = _normalize_url(f"http://{host}:{port}")
        if base_url is None:
            return self.async_abort(reason="invalid_discovery_info")
        if self._is_duplicate(base_url):
            return self.async_abort(reason="already_configured")

        await self.async_set_unique_id(discovery_info.uuid)
        self._abort_if_unique_id_configured(updates={CONF_BASE_URL: base_url})
        self._discovered_url = base_url
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Confirm a discovered server and validate its optional token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if self._is_duplicate(self._discovered_url):
                return self.async_abort(reason="already_configured")
            data = {
                CONF_BASE_URL: self._discovered_url,
                CONF_TOKEN: _token(user_input),
            }
            if (error := await self._async_validate(data)) is None:
                if self._is_duplicate(self._discovered_url):
                    return self.async_abort(reason="already_configured")
                return self.async_create_entry(title="Rustatio", data=data)
            errors["base"] = error

        return self.async_show_form(
            step_id="hassio_confirm",
            data_schema=vol.Schema(_token_field()),
            errors=errors,
            description_placeholders={"base_url": self._discovered_url},
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Allow the Rustatio URL or token to be changed from the UI."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        stored_url = entry.data[CONF_BASE_URL]
        base_url = _normalize_url(stored_url) or DEFAULT_BASE_URL

        if user_input is not None:
            if (normalized := _normalize_url(user_input[CONF_BASE_URL])) is None:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                base_url = normalized
                if self._is_duplicate(base_url, entry.entry_id):
                    return self.async_abort(reason="already_configured")
                token = _token(user_input)
                stored_token = entry.data.get(CONF_TOKEN, "")
                if user_input.get(CONF_CLEAR_TOKEN):
                    if token:
                        errors[CONF_TOKEN] = "conflicting_token_options"
                elif not token and stored_token:
                    if base_url == _normalize_url(stored_url):
                        token = stored_token
                    else:
                        errors[CONF_TOKEN] = "token_required_for_new_url"

                if not errors:
                    data = {CONF_BASE_URL: base_url, CONF_TOKEN: token}
                    if (error := await self._async_validate(data)) is None:
                        if self._is_duplicate(base_url, entry.entry_id):
                            return self.async_abort(reason="already_configured")
                        return self.async_update_reload_and_abort(
                            entry, data_updates=data
                        )
                    errors["base"] = error

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(base_url, reconfigure=True),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> ConfigFlowResult:
        """Start reauthentication after a rejected token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Request and validate a replacement Rustatio token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {
                CONF_BASE_URL: entry.data[CONF_BASE_URL],
                CONF_TOKEN: _token(user_input),
            }

            if (error := await self._async_validate(data)) is None:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_TOKEN: data[CONF_TOKEN]},
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(_token_field()),
            errors=errors,
        )

    def _is_duplicate(
        self, base_url: str, exclude_entry_id: str | None = None
    ) -> bool:
        """Compare normalized URLs without rewriting existing entries."""
        return any(
            entry.entry_id != exclude_entry_id
            and _normalize_url(entry.data.get(CONF_BASE_URL, "")) == base_url
            for entry in self._async_current_entries()
        )

    async def _async_validate(self, data: dict[str, str]) -> str | None:
        """Validate access to the configured Rustatio API."""
        api = RustatioApi(
            async_get_clientsession(self.hass),
            data[CONF_BASE_URL],
            data[CONF_TOKEN] or None,
        )

        try:
            await api.async_get_instance_summaries()
            await api.async_get_watch_status()
        except RustatioAuthError:
            return "invalid_auth"
        except RustatioConnectionError:
            return "cannot_connect"
        except RustatioApiError:
            return "invalid_response"
        except Exception:  # noqa: BLE001
            _LOGGER.error("Unexpected error while validating the Rustatio API")
            return "unknown"

        return None


def _normalize_url(value: str) -> str | None:
    """Validate an HTTP base URL and preserve its proxy path."""
    value = value.strip()
    if any(char.isspace() or ord(char) < 32 for char in value) or any(
        char in value for char in "?#\\"
    ):
        return None
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
    except ValueError:
        return None
    bracket_suffix = url.netloc.partition("]")[2]
    if (
        url.scheme not in ("http", "https")
        or not host
        or "@" in url.netloc
        or url.netloc.endswith(":")
        or (url.netloc.startswith("[") and bracket_suffix
            and not bracket_suffix.startswith(":"))
        or port == 0
    ):
        return None
    authority = f"[{host}]" if ":" in host else host
    default_port = 80 if url.scheme == "http" else 443
    if port is not None and port != default_port:
        authority = f"{authority}:{port}"
    return urlunsplit((url.scheme, authority, url.path.rstrip("/"), "", ""))


def _token(user_input: Mapping[str, Any]) -> str:
    """Read the submitted token."""
    return user_input.get(CONF_TOKEN, "").strip()


def _token_field() -> dict[vol.Optional, TextSelector]:
    """Build a password field without a default or suggestion."""
    return {
        vol.Optional(CONF_TOKEN): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
    }


def _schema(base_url: str, *, reconfigure: bool = False) -> vol.Schema:
    """Build the setup or reconfigure form without a stored token."""
    fields: dict[vol.Marker, TextSelector | BooleanSelector] = {
        vol.Required(CONF_BASE_URL, default=base_url): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        ),
        **_token_field(),
    }
    if reconfigure:
        fields[vol.Optional(CONF_CLEAR_TOKEN, default=False)] = BooleanSelector()
    return vol.Schema(fields)
