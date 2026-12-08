from datetime import date
import re

import requests
from django.conf import settings
from django.core.cache import cache


TOKEN_URL = "https://customerapiauth.fortinet.com/api/v1/oauth/token/"
POINTS_URL = "https://support.fortinet.com/ES/api/fortiflex/v2/entitlements/points"
ENTITLEMENTS_URL = "https://support.fortinet.com/ES/api/fortiflex/v2/entitlements/list"
CONFIGS_URL = "https://support.fortinet.com/ES/api/fortiflex/v2/configs/list"


class FortiFlexError(Exception):
    """Raised when FortiFlex credentials or API responses are invalid."""


def fetch_entitlements(start_date: date, end_date: date) -> list[dict]:
    """Fetch FortiFlex point consumption for one account and date range."""
    username = getattr(settings, "FORTIFLEX_API_USERNAME", "")
    password = getattr(settings, "FORTIFLEX_API_PASSWORD", "")
    account_id = getattr(settings, "FORTIFLEX_ACCOUNT_ID", "")
    program_serial = getattr(settings, "FORTIFLEX_PROGRAM_SERIAL_NUMBER", "")
    if not all((username, password, account_id, program_serial)):
        raise FortiFlexError(
            "Configure as variáveis de acesso da FortiFlex no arquivo .env."
        )
    try:
        account_id = int(account_id)
    except (TypeError, ValueError) as exc:
        raise FortiFlexError("FORTIFLEX_ACCOUNT_ID precisa ser numérico.") from exc

    try:
        points_response = _authenticated_post(
            POINTS_URL, username, password,
            {
                "accountId": account_id,
                "programSerialNumber": program_serial,
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
            },
        )
        points_response.raise_for_status()
        payload = points_response.json()
    except requests.RequestException as exc:
        raise FortiFlexError("Falha de comunicação com a API FortiFlex.") from exc
    except ValueError as exc:
        raise FortiFlexError("A API FortiFlex retornou JSON inválido.") from exc

    status = payload.get("status")
    if status not in (None, 0, "0", "success"):
        message = payload.get("message") or "A API recusou a consulta."
        raise FortiFlexError(f"Falha na consulta FortiFlex: {message}")

    entitlements = payload.get("entitlements")
    if not isinstance(entitlements, list):
        raise FortiFlexError("Resposta FortiFlex sem a lista 'entitlements'.")
    return entitlements


def _get_access_token(username: str, password: str, force_refresh: bool = False) -> str:
    """Reuse access tokens, refresh with refresh_token when supported, then use password grant."""
    cache_key = f"fortiflex-token:{username}"
    refresh_key = f"{cache_key}:refresh"
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached
    refresh_token = cache.get(refresh_key)
    if refresh_token:
        try:
            response = requests.post(
                TOKEN_URL,
                json={"client_id": "flexvm", "grant_type": "refresh_token", "refresh_token": refresh_token},
                timeout=(5, 20),
            )
            response.raise_for_status()
            payload = response.json()
            access_token = payload.get("access_token")
            if access_token:
                _cache_token_response(cache_key, refresh_key, payload)
                return access_token
        except (requests.RequestException, ValueError):
            # FortiFlex documents password grant; fallback keeps renewal working if refresh grant is rejected.
            cache.delete(refresh_key)
    try:
        response = requests.post(
            TOKEN_URL,
            json={"username": username, "password": password, "client_id": "flexvm", "grant_type": "password"},
            timeout=(5, 20),
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise FortiFlexError("Falha de comunicação com a autenticação FortiFlex.") from exc
    except ValueError as exc:
        raise FortiFlexError("A autenticação FortiFlex retornou JSON inválido.") from exc
    access_token = payload.get("access_token")
    if not access_token:
        raise FortiFlexError("A FortiFlex não retornou access_token.")
    _cache_token_response(cache_key, refresh_key, payload)
    return access_token


def _cache_token_response(cache_key: str, refresh_key: str, payload: dict) -> None:
    access_token = payload.get("access_token")
    try:
        ttl = max(60, int(payload.get("expires_in", 3600)) - 120)
    except (ValueError, TypeError):
        ttl = 3480
    cache.set(cache_key, access_token, timeout=ttl)
    refresh_token = payload.get("refresh_token")
    if refresh_token:
        cache.set(refresh_key, refresh_token, timeout=30 * 24 * 60 * 60)


def _authenticated_post(url: str, username: str, password: str, body: dict):
    token = _get_access_token(username, password)
    response = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=(5, 30))
    if response.status_code == 401:
        token = _get_access_token(username, password, force_refresh=True)
        response = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=(5, 30))
    return response


def fetch_asset_details() -> dict[str, dict]:
    """Resolve serials to product, description, status, dates, and client label."""
    username = getattr(settings, "FORTIFLEX_API_USERNAME", "")
    password = getattr(settings, "FORTIFLEX_API_PASSWORD", "")
    account_id = getattr(settings, "FORTIFLEX_ACCOUNT_ID", "")
    program_serial = getattr(settings, "FORTIFLEX_PROGRAM_SERIAL_NUMBER", "")
    if not all((username, password, account_id, program_serial)):
        raise FortiFlexError("Configure as variáveis de acesso da FortiFlex no arquivo .env.")
    try:
        account_id = int(account_id)
    except (TypeError, ValueError) as exc:
        raise FortiFlexError("FORTIFLEX_ACCOUNT_ID precisa ser numérico.") from exc

    body = {"accountId": account_id, "programSerialNumber": program_serial}
    try:
        entitlement_response = _authenticated_post(ENTITLEMENTS_URL, username, password, body)
        entitlement_response.raise_for_status()
        config_response = _authenticated_post(CONFIGS_URL, username, password, body)
        config_response.raise_for_status()
        entitlement_payload, config_payload = entitlement_response.json(), config_response.json()
    except requests.RequestException as exc:
        raise FortiFlexError("Falha de comunicação com a API FortiFlex.") from exc
    except ValueError as exc:
        raise FortiFlexError("A API FortiFlex retornou JSON inválido.") from exc
    for payload in (entitlement_payload, config_payload):
        if payload.get("status") not in (None, 0, "0", "success"):
            raise FortiFlexError(payload.get("message") or "Falha ao consultar produtos na FortiFlex.")
    entitlements = entitlement_payload.get("entitlements", [])
    configs = config_payload.get("configs", [])
    configurations = {}
    for config in configs:
        product_type = config.get("productType") or {}
        configurations[str(config.get("id"))] = {
            "product_name": product_type.get("name") or "Produto não identificado",
            "configuration_name": config.get("name") or "Configuração não identificada",
        }
    details = {}
    for item in entitlements:
        serial = item.get("serialNumber")
        if not serial:
            continue
        description = str(item.get("description") or "")
        client_name = re.split(r"[|;\r\n]", description, maxsplit=1)[0].strip()
        client_name = re.sub(r"^cliente\s*:\s*", "", client_name, flags=re.IGNORECASE).strip()
        config = configurations.get(str(item.get("configId")), {})
        details[serial] = {
            "product_name": config.get("product_name", "Produto não identificado"),
            "configuration_name": config.get("configuration_name", "Configuração não identificada"),
            "description": description,
            "client_name": client_name or "Cliente não identificado",
            "status": str(item.get("status") or ""),
            "start_date": str(item.get("startDate") or ""),
            "end_date": str(item.get("endDate") or ""),
        }
    return details


def fetch_product_names() -> dict[str, str]:
    """Backward-compatible product name lookup."""
    return {serial: details["product_name"] for serial, details in fetch_asset_details().items()}
