"""Provider adapters for Enock Shopping Center payments.

Credentials are read only from environment variables.  Adapters raise ProviderError
when credentials are missing or a provider rejects a request, allowing the API layer
to expose a safe, provider-neutral response.
"""
import base64
import json
import os
import uuid
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ProviderError(Exception):
    pass


def _json_request(method, url, *, headers=None, payload=None, timeout=30):
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(url, data=body, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}
    except HTTPError as exc:
        # Do not read or retain raw provider error bodies; they may contain
        # personal data, credentials, or transaction details.
        raise ProviderError(f"Payment provider returned HTTP {exc.code}.") from exc
    except URLError as exc:
        raise ProviderError(f"Provider connection failed: {exc.reason}") from exc


def _normalize_mtn_msisdn(phone, *, production_uganda=False):
    """Return an ASCII-digit MSISDN; normalize common Uganda local formats."""
    raw = str(phone or "").strip()
    if not raw or any(ord(char) < 32 or ord(char) == 127 for char in raw):
        raise ProviderError("A valid mobile money phone number is required.")
    if any(char not in "0123456789+ ()-." for char in raw):
        raise ProviderError("Phone number contains unsupported characters.")
    digits = "".join(char for char in raw if "0" <= char <= "9")
    if production_uganda:
        if len(digits) == 10 and digits.startswith("0"):
            digits = "256" + digits[1:]
        elif len(digits) == 9 and digits.startswith("7"):
            digits = "256" + digits
        if len(digits) != 12 or not digits.startswith("256"):
            raise ProviderError("MTN Uganda requires a 256-prefixed Ugandan mobile number.")
    elif not 9 <= len(digits) <= 15:
        raise ProviderError("Enter a mobile number with 9 to 15 digits.")
    return digits


class MTNMoMoProvider:
    name = "mtn_momo"

    SANDBOX_BASE_URL = "https://sandbox.momodeveloper.mtn.com"
    PRODUCTION_BASE_URL = "https://momoapi.momo.africa"

    def __init__(self):
        self.base_url = os.getenv("MTN_MOMO_BASE_URL", self.SANDBOX_BASE_URL).rstrip("/")
        self.subscription_key = os.getenv("MTN_MOMO_SUBSCRIPTION_KEY", "")
        self.user_id = os.getenv("MTN_MOMO_USER_ID", "")
        self.credential_token = os.getenv("MTN_MOMO_CREDENTIAL_TOKEN", "")
        # Legacy API User/API Key credentials are accepted only for sandbox.
        self.api_user = os.getenv("MTN_MOMO_API_USER", "")
        self.api_key = os.getenv("MTN_MOMO_API_KEY", "")
        self.target_environment = os.getenv("MTN_MOMO_TARGET_ENVIRONMENT", "sandbox").strip().lower()
        self.live_money_enabled = os.getenv("ETG_LIVE_MONEY_ENABLED", "false").strip().lower() == "true"
        is_sandbox = self.base_url == self.SANDBOX_BASE_URL
        self.currency = os.getenv(
            "MTN_MOMO_CURRENCY", "EUR" if is_sandbox else "UGX"
        ).strip().upper()
        self.is_sandbox = is_sandbox

    def configured(self):
        if not self.subscription_key or not self.base_url.startswith("https://"):
            return False
        if self.is_sandbox:
            return (
                self.target_environment == "sandbox"
                and self.currency == "EUR"
                and bool(self.api_user and self.api_key)
            )
        # Production is restricted to MTN's currently documented One API
        # endpoint and the new Partner Portal credential pair.
        return (
            self.base_url == self.PRODUCTION_BASE_URL
            and self.live_money_enabled
            and self.target_environment == "mtnuganda"
            and self.currency == "UGX"
            and bool(self.user_id and self.credential_token)
        )

    def _authorization_credentials(self):
        if self.is_sandbox:
            return self.api_user, self.api_key
        return self.user_id, self.credential_token

    def supports_currency(self, currency):
        return str(currency or "").strip().upper() == self.currency

    def _token(self):
        if not self.configured():
            raise ProviderError("MTN MoMo credentials are not configured.")
        username, password = self._authorization_credentials()
        raw = f"{username}:{password}".encode()
        auth = base64.b64encode(raw).decode()
        status, data = _json_request(
            "POST",
            f"{self.base_url}/collection/token/",
            headers={
                "Authorization": f"Basic {auth}",
                "Ocp-Apim-Subscription-Key": self.subscription_key,
                "X-Target-Environment": self.target_environment,
            },
        )
        token = data.get("access_token")
        if not token:
            raise ProviderError("MTN token response did not contain an access token.")
        return token

    def collect(self, *, amount: Decimal, currency: str, phone: str, reference: str, external_id: str = ""):
        if not self.supports_currency(currency):
            raise ProviderError(
                f"MTN MoMo {self.target_environment} expects {self.currency}; order currency does not match."
            )
        try:
            transaction_id = str(uuid.UUID(str(reference)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProviderError("MTN transaction reference must be a UUID v4.") from exc
        if uuid.UUID(transaction_id).version != 4:
            raise ProviderError("MTN transaction reference must be a UUID v4.")
        external_id = str(external_id or "").strip()
        if not external_id or len(external_id) > 160:
            raise ProviderError("MTN external order reference is invalid.")
        phone = _normalize_mtn_msisdn(phone, production_uganda=not self.is_sandbox)
        token = self._token()
        status, data = _json_request(
            "POST",
            f"{self.base_url}/collection/v1_0/requesttopay",
            headers={
                "Authorization": f"Bearer {token}",
                "Ocp-Apim-Subscription-Key": self.subscription_key,
                "X-Reference-Id": transaction_id,
                "X-Target-Environment": self.target_environment,
            },
            payload={
                "amount": str(amount),
                "currency": self.currency,
                "externalId": external_id,
                "payer": {"partyIdType": "MSISDN", "partyId": phone},
                "payerMessage": f"Enock Shopping Center payment {external_id}",
                "payeeNote": f"Order payment {external_id}",
            },
        )
        return {
            "reference": transaction_id,
            "provider_status": str(data.get("status") or "PENDING")[:40],
            "http_status": status,
        }

    def status(self, reference: str):
        if not reference or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in reference):
            raise ProviderError("Invalid MTN transaction reference.")
        token = self._token()
        status, data = _json_request(
            "GET",
            f"{self.base_url}/collection/v1_0/requesttopay/{reference}",
            headers={
                "Authorization": f"Bearer {token}",
                "Ocp-Apim-Subscription-Key": self.subscription_key,
                "X-Target-Environment": self.target_environment,
            },
        )
        return {"provider_status": data.get("status"), "provider_response": data, "http_status": status}


class AirtelMoneyProvider:
    """Disabled adapter until the merchant-specific Airtel Uganda contract is verified."""

    name = "airtel_money"

    def __init__(self):
        self.client_id = os.getenv("AIRTEL_MONEY_CLIENT_ID", "")
        self.client_secret = os.getenv("AIRTEL_MONEY_CLIENT_SECRET", "")
        self.country = os.getenv("AIRTEL_MONEY_COUNTRY", "UG")
        self.currency = os.getenv("AIRTEL_MONEY_CURRENCY", "UGX")

    def configured(self):
        # Credentials alone are insufficient: the current endpoint, signing,
        # status-query and disbursement contracts must be verified first.
        return False

    def collect(self, *, amount: Decimal, currency: str, phone: str, reference: str):
        raise ProviderError(
            "Airtel Money is disabled until the approved Uganda collection "
            "contract, callback authentication and transaction-status API are verified."
        )

    def status(self, reference: str):
        raise ProviderError(
            "Airtel Money status checks are disabled until the approved Uganda API contract is verified."
        )


_STRIPE_ZERO_DECIMAL_CURRENCIES = {
    "BIF", "CLP", "DJF", "GNF", "JPY", "KMF", "KRW", "MGA",
    "PYG", "RWF", "VND", "VUV", "XAF", "XOF", "XPF",
}


def _stripe_currency_exponent(currency):
    code = str(currency).upper()
    # Stripe retains a two-decimal representation for UGX for backwards
    # compatibility, and requires amounts to be whole shillings.
    if code in {"UGX", "ISK"}:
        return 2
    return 0 if code in _STRIPE_ZERO_DECIMAL_CURRENCIES else 2


def _stripe_minor_units(amount, currency):
    value = Decimal(str(amount))
    if not value.is_finite() or value <= 0:
        raise ProviderError("Card payment amount must be a positive finite value.")
    exponent = _stripe_currency_exponent(currency)
    minor = value * (Decimal(10) ** exponent)
    if minor != minor.to_integral_value():
        raise ProviderError("Card payment amount has unsupported fractional currency precision.")
    if currency.upper() in {"UGX", "ISK"} and value != value.to_integral_value():
        raise ProviderError("Stripe requires UGX and ISK card amounts to be whole currency units.")
    minor_int = int(minor)
    if minor_int > 999_999_999_999:
        raise ProviderError("Card payment amount exceeds the supported processor limit.")
    return minor_int


def _stripe_major_units(amount, currency):
    exponent = _stripe_currency_exponent(currency)
    return str(Decimal(int(amount)) / (Decimal(10) ** exponent))


class CardProvider:
    """Stripe-compatible card architecture.

    The SDK is optional at runtime. When STRIPE_SECRET_KEY is set, the adapter
    creates a PaymentIntent; otherwise it reports configuration_required.
    """
    name = "card"

    def __init__(self):
        self.secret_key = os.getenv("STRIPE_SECRET_KEY", "")
        self.api_version = os.getenv("STRIPE_API_VERSION", "")

    def configured(self):
        if self.secret_key.startswith("sk_test_"):
            return True
        if self.secret_key.startswith("sk_live_"):
            return os.getenv("ETG_LIVE_MONEY_ENABLED", "false").strip().lower() == "true"
        return False

    def create_intent(self, *, amount: Decimal, currency: str, reference: str):
        if not self.configured():
            raise ProviderError("Card processor credentials are not configured.")
        try:
            import stripe
        except ImportError as exc:
            raise ProviderError("The optional Stripe SDK is not installed.") from exc
        stripe.api_key = self.secret_key
        if self.api_version:
            stripe.api_version = self.api_version
        try:
            intent = stripe.PaymentIntent.create(
                amount=_stripe_minor_units(amount, currency),
                currency=currency.lower(),
                automatic_payment_methods={"enabled": True},
                metadata={"enock_reference": reference},
                idempotency_key=reference,
            )
        except ProviderError:
            raise
        except Exception as exc:
            # A timeout may happen after Stripe accepted the request. The
            # caller keeps the idempotency reference and blocks blind retries.
            raise ProviderError("Card processor could not confirm intent creation; manual status review is required.") from exc
        return {
            "reference": intent.id,
            "client_secret": intent.client_secret,
        }

    def status(self, reference: str):
        if not self.configured():
            raise ProviderError("Card processor credentials are not configured.")
        try:
            import stripe
        except ImportError as exc:
            raise ProviderError("The optional Stripe SDK is not installed.") from exc
        stripe.api_key = self.secret_key
        if self.api_version:
            stripe.api_version = self.api_version
        try:
            if str(reference).startswith("pi_"):
                intent = stripe.PaymentIntent.retrieve(reference)
            else:
                # Recover an intent when create-intent timed out after Stripe
                # accepted it. Search indexing is eventually consistent, so
                # an empty result stays pending/manual-review and is never
                # interpreted as proof that no charge exists.
                escaped_reference = str(reference).replace("\\", "\\\\").replace("'", "\\'")
                matches = stripe.PaymentIntent.search(
                    query=f"metadata['enock_reference']:'{escaped_reference}'",
                    limit=2,
                )
                intents = getattr(matches, "data", []) or []
                if len(intents) != 1:
                    raise ProviderError("Card payment intent recovery is not yet conclusive.")
                intent = intents[0]
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError("Card processor status could not be retrieved.") from exc
        metadata = getattr(intent, "metadata", {}) or {}
        currency = str(getattr(intent, "currency", "") or "").upper()
        amount = getattr(intent, "amount", None)
        if not currency or amount is None:
            raise ProviderError("Card processor returned incomplete payment details.")
        try:
            normalized_amount = _stripe_major_units(amount, currency)
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise ProviderError("Card processor returned an invalid payment amount.") from exc
        return {
            "reference": str(getattr(intent, "id", "") or ""),
            "client_secret": str(getattr(intent, "client_secret", "") or ""),
            "provider_status": str(getattr(intent, "status", "") or "").upper(),
            "provider_response": {
                "amount": normalized_amount,
                "currency": currency,
                "externalId": str(metadata.get("enock_reference", "")),
            },
        }


def get_payment_provider(name):
    providers = {"mtn_momo": MTNMoMoProvider, "airtel_money": AirtelMoneyProvider, "card": CardProvider}
    try:
        return providers[name]()
    except KeyError as exc:
        raise ProviderError(f"Unsupported payment provider: {name}") from exc
