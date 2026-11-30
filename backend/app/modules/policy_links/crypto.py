"""HMAC hashing, Fernet encryption, normalization, and masking for policy references."""

import base64
import hashlib
import hmac
import re

from cryptography.fernet import Fernet

from app.core.config import get_settings


def normalize_registration_number(raw_reg: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", raw_reg.strip().upper())


def normalize_policy_number(raw_policy: str) -> str:
    return re.sub(r"\s+", "", raw_policy.strip().upper())


def mask_policy_number(normalized_policy: str) -> str:
    if len(normalized_policy) <= 4:
        return "****"
    return f"{'*' * (len(normalized_policy) - 4)}{normalized_policy[-4:]}"


def compute_policy_ref_hmac(provider: str, normalized_policy: str) -> str:
    settings = get_settings()
    msg = f"{provider.strip().upper()}:{normalized_policy}".encode()
    key = settings.policy_ref_hmac_key.encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.policy_ref_encryption_key:
        return Fernet(settings.policy_ref_encryption_key.encode())
    # Derive deterministic 32-byte Fernet key only for local/test when explicit key is unset
    digest = hashlib.sha256(settings.policy_ref_hmac_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_policy_reference(normalized_policy: str) -> str:
    return _get_fernet().encrypt(normalized_policy.encode()).decode()
