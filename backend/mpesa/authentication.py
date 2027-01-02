import hashlib
import os
import threading
from urllib.parse import urlsplit

import requests

from django.core.cache import cache


class MpesaConfigurationError(Exception):
    """Raised when Daraja configuration is incomplete."""


class MpesaAuthenticationError(Exception):
    """Raised when Daraja authentication fails."""


_TOKEN_LOCK = threading.Lock()


def get_mpesa_callback_secret():
    """
    Read and validate the secret used to protect the
    public Safaricom callback URL.

    Generate this secret once and keep it in the backend
    environment variables.
    """

    callback_secret = os.getenv(
        "MPESA_CALLBACK_SECRET",
        "",
    ).strip()

    if len(callback_secret) < 32:
        raise MpesaConfigurationError(
            "MPESA_CALLBACK_SECRET must contain "
            "at least 32 characters."
        )

    return callback_secret


def get_mpesa_configuration():
    """
    Read Daraja configuration from environment variables.

    Sandbox is the default environment.
    """

    environment = os.getenv(
        "MPESA_ENV",
        "sandbox",
    ).strip().lower()

    if environment not in ("sandbox", "production"):
        raise MpesaConfigurationError(
            "MPESA_ENV must be sandbox or production."
        )

    consumer_key = os.getenv(
        "MPESA_CONSUMER_KEY",
        "",
    ).strip()

    consumer_secret = os.getenv(
        "MPESA_CONSUMER_SECRET",
        "",
    ).strip()

    shortcode = os.getenv(
        "MPESA_SHORTCODE",
        "",
    ).strip()

    passkey = os.getenv(
        "MPESA_PASSKEY",
        "",
    ).strip()

    callback_url = os.getenv(
        "MPESA_CALLBACK_URL",
        "",
    ).strip()

    transaction_type = os.getenv(
        "MPESA_TRANSACTION_TYPE",
        "CustomerPayBillOnline",
    ).strip()

    if not consumer_key:
        raise MpesaConfigurationError(
            "MPESA_CONSUMER_KEY is not configured."
        )

    if not consumer_secret:
        raise MpesaConfigurationError(
            "MPESA_CONSUMER_SECRET is not configured."
        )

    if not shortcode:
        raise MpesaConfigurationError(
            "MPESA_SHORTCODE is not configured."
        )

    if not passkey:
        raise MpesaConfigurationError(
            "MPESA_PASSKEY is not configured."
        )

    if not callback_url:
        raise MpesaConfigurationError(
            "MPESA_CALLBACK_URL is not configured."
        )

    if transaction_type not in (
        "CustomerPayBillOnline",
        "CustomerBuyGoodsOnline",
    ):
        raise MpesaConfigurationError(
            "Invalid MPESA_TRANSACTION_TYPE."
        )

    callback_secret = get_mpesa_callback_secret()

    parsed_callback_url = urlsplit(callback_url)

    if parsed_callback_url.scheme.lower() != "https":
        raise MpesaConfigurationError(
            "M-PESA callback URL must use HTTPS."
        )

    if not parsed_callback_url.netloc:
        raise MpesaConfigurationError(
            "MPESA_CALLBACK_URL must contain a valid hostname."
        )

    if parsed_callback_url.query or parsed_callback_url.fragment:
        raise MpesaConfigurationError(
            "M-PESA callback URL must not contain "
            "query parameters or fragments."
        )

    expected_callback_path = (
        f"/api/mpesa/callback/{callback_secret}/"
    )

    if parsed_callback_url.path != expected_callback_path:
        raise MpesaConfigurationError(
            "MPESA_CALLBACK_URL must end with the configured "
            "M-PESA callback secret path."
        )

    base_url = (
        "https://sandbox.safaricom.co.ke"
        if environment == "sandbox"
        else "https://api.safaricom.co.ke"
    )

    return {
        "environment": environment,
        "base_url": base_url,
        "consumer_key": consumer_key,
        "consumer_secret": consumer_secret,
        "shortcode": shortcode,
        "passkey": passkey,
        "callback_url": callback_url,
        "callback_secret": callback_secret,
        "transaction_type": transaction_type,
    }


def get_access_token():
    """
    Obtain a Daraja OAuth access token.

    Tokens are cached to avoid unnecessary authentication requests.
    """

    config = get_mpesa_configuration()

    consumer_key = config["consumer_key"]
    consumer_secret = config["consumer_secret"]

    key_hash = hashlib.sha256(
        consumer_key.encode("utf-8")
    ).hexdigest()[:16]

    cache_key = (
        f"mpesa_token_"
        f"{config['environment']}_"
        f"{key_hash}"
    )

    cached_token = cache.get(cache_key)

    if cached_token:
        return cached_token

    with _TOKEN_LOCK:

        cached_token = cache.get(cache_key)

        if cached_token:
            return cached_token

        token_url = (
            f"{config['base_url']}"
            "/oauth/v1/generate"
        )

        try:
            response = requests.get(
                token_url,
                params={
                    "grant_type": "client_credentials",
                },
                auth=(
                    consumer_key,
                    consumer_secret,
                ),
                headers={
                    "Accept": "application/json",
                },
                timeout=(5, 20),
            )

            response.raise_for_status()

            data = response.json()

        except requests.RequestException as exc:
            raise MpesaAuthenticationError(
                "Unable to communicate with "
                "Safaricom authentication service."
            ) from exc

        except ValueError as exc:
            raise MpesaAuthenticationError(
                "Safaricom returned an invalid "
                "authentication response."
            ) from exc

        access_token = data.get("access_token")

        if not access_token:
            raise MpesaAuthenticationError(
                "Safaricom did not return an access token."
            )

        try:
            expires_in = int(
                data.get("expires_in", 3599)
            )
        except (TypeError, ValueError):
            expires_in = 3599

        # Refresh before the actual expiry time.
        cache_timeout = max(
            60,
            expires_in - 60,
        )

        cache.set(
            cache_key,
            access_token,
            timeout=cache_timeout,
        )

        return access_token