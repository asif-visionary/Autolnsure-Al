"""Core configuration loaded strictly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["local", "development", "test", "staging", "production"] = "local"
    app_name: str = "AutoInsure AI API"
    log_level: str = "INFO"
    allowed_origins: str = "http://localhost:5173"
    enable_demo_accounts: bool = False
    supabase_project_ref: str = ""

    database_url: str = ""
    sync_database_url: str = ""
    migration_database_url: str = ""
    db_user: str = ""
    db_password: str = ""
    db_host: str = ""
    db_port: int = 5432
    db_name: str = "postgres"
    db_sslmode: str = "require"

    supabase_url: str = "https://example.supabase.co"
    supabase_jwks_url: str = ""
    supabase_jwt_issuer: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""

    # Allowed strictly in local/test for deterministic unit/integration tests when JWKS is mocked/overridden
    test_jwt_public_key_pem: str = ""

    policy_ref_hmac_key: str = Field(default="local-dev-hmac-key-change-in-production-32b")
    policy_ref_encryption_key: str = Field(default="")
    ip_hash_salt: str = Field(default="local-dev-ip-salt-change-in-production")

    policy_verification_provider: Literal["unavailable", "sandbox_fixture"] = "unavailable"
    redis_url: str = ""

    # Phase 2: Profile Avatar Private Storage & Dashboard Thresholds
    avatar_storage_backend: Literal["unavailable", "local_dev", "supabase_storage"] = "local_dev"
    avatar_storage_bucket: str = "customer-avatars"
    avatar_local_storage_dir: str = ".local_private_storage"
    avatar_max_bytes: int = 2_097_152
    avatar_min_dimension: int = 64
    avatar_max_dimension: int = 4096
    avatar_signed_url_ttl_seconds: int = 300
    avatar_upload_url_ttl_seconds: int = 300
    avatar_signing_secret: str = Field(default="local-dev-avatar-secret-change-in-production-32b")
    renewal_reminder_window_days: int = 30
    renewal_urgent_window_days: int = 7

    # Phase 3: Vehicle/Policy Private Document Storage & Insurance Provider Adapter
    document_storage_backend: Literal["unavailable", "local_dev", "supabase_storage"] = "local_dev"
    document_storage_bucket: str = "customer-documents"
    document_local_storage_dir: str = ".local_private_documents"
    document_max_bytes: int = 10_485_760
    document_signed_url_ttl_seconds: int = 180
    document_signing_secret: str = Field(default="local-dev-doc-secret-change-in-production-32b")
    insurance_provider_mode: Literal["unavailable", "sandbox_fixture"] = "unavailable"

    # Phase 5: Document Intelligence, PaddleOCR, Malware Scan & ML Claim Prediction
    ocr_provider_mode: Literal["unavailable", "paddleocr"] = "paddleocr"
    ocr_max_pdf_pages: int = 30
    ocr_timeout_seconds: int = 60
    ocr_use_gpu: bool = False
    clamav_enabled: bool = False
    clamav_host: str = "127.0.0.1"
    clamav_port: int = 3310
    ml_models_dir: str = "ml_artifacts"
    ml_inference_enabled: bool = True
    internal_service_token: str = Field(default="local-dev-internal-token-change-in-production-32b")

    # Phase 6: Razorpay Payment Gateway, UPI, Webhooks & Reconciliation
    payment_gateway_mode: Literal["unavailable", "razorpay_test", "razorpay_live"] = "unavailable"
    razorpay_test_key_id: str = ""
    razorpay_test_key_secret: str = ""
    razorpay_live_key_id: str = ""
    razorpay_live_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_api_base_url: str = "https://api.razorpay.com/v1"
    razorpay_merchant_name: str = "AutoInsure AI"
    razorpay_capture_mode: Literal["automatic", "manual"] = "automatic"
    razorpay_qr_enabled: bool = False
    razorpay_order_ttl_seconds: int = 900

    # Phase 7: Repair Tracking, Garage Directory, Maps/Geocoding, Roadside & Support
    garage_directory_mode: Literal["database", "unavailable"] = "database"
    geocoding_provider_mode: Literal["unavailable", "nominatim", "sandbox_fixture"] = "unavailable"
    geocoding_user_agent: str = "AutoInsureAI/1.0"
    map_tile_provider_mode: Literal["unavailable", "openstreetmap"] = "openstreetmap"
    roadside_provider_mode: Literal["unavailable", "sandbox_fixture"] = "unavailable"
    roadside_webhook_secret: str = ""
    repair_webhook_secret: str = ""

    # Phase 8: InsureMate AI Assistant (Ollama + Gemma 3 4B / Google Gemini)
    insuremate_enabled: bool = True
    insuremate_provider: Literal["ollama", "gemini", "unavailable"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_chat_model: str = "gemma3:4b"
    ollama_embedding_model: str = "embeddinggemma"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_max_output_tokens: int = 700
    gemini_max_retries: int = 2
    insuremate_request_timeout_seconds: int = 45
    insuremate_max_tool_calls: int = 2
    insuremate_max_message_length: int = 4000
    insuremate_history_window: int = 12
    insuremate_streaming_enabled: bool = True
    insuremate_default_language: Literal["en", "ta"] = "en"
    insuremate_enable_feedback: bool = True

    # Phase 9: Communications, Brevo, External Grievance & Privacy Settings
    email_provider_mode: Literal["unavailable", "smtp", "resend", "brevo"] = "unavailable"
    email_from_address: str = "no-reply@autoinsure.local"
    sms_provider_mode: Literal["unavailable", "msg91", "twilio", "brevo"] = "unavailable"
    sms_dlt_entity_id: str = ""
    sms_dlt_sender_id: str = ""
    whatsapp_provider_mode: Literal["unavailable", "meta_cloud", "brevo"] = "unavailable"
    whatsapp_business_phone_id: str = ""
    brevo_api_key: str = ""
    brevo_api_base_url: str = "https://api.brevo.com/v3"
    brevo_sender_email: str = ""
    brevo_sender_name: str = "AutoInsure AI"
    brevo_sms_sender: str = "AutoInsureAI"
    brevo_whatsapp_enabled: bool = False
    brevo_whatsapp_sender_number: str = ""
    brevo_timeout_seconds: float = 10.0
    brevo_max_retries: int = 2
    notification_webhook_secret: str = "dev-only-notification-webhook-secret"  # noqa: S105
    external_grievance_provider_mode: Literal["unavailable", "configured"] = "unavailable"
    privacy_policy_version: str = "2026-11"
    terms_of_service_version: str = "2026-11"

    # India PIN Code Lookup API (CC BY-NC 4.0 non-commercial demo integration)
    pincode_provider: Literal["india_pincode_api", "unavailable"] = "india_pincode_api"
    pincode_api_base_url: str = "https://aniket-thapa.github.io/india-pincode-api"
    pincode_lookup_enabled: bool = True
    pincode_cache_ttl_seconds: int = 2592000
    pincode_timeout_seconds: float = 8.0

    # OSRM Routing API (Public Demo / Self-Hostable)
    osrm_enabled: bool = True
    osrm_base_url: str = "https://router.project-osrm.org"
    osrm_profile: str = "driving"
    osrm_protocol_version: str = "v1"
    osrm_timeout_seconds: float = 15.0
    osrm_max_locations: int = 10
    osrm_max_requests_per_second: float = 1.0
    osrm_enable_route: bool = True
    osrm_enable_nearest: bool = True
    osrm_enable_table: bool = True
    osrm_cache_ttl_seconds: int = 300

    # Overpass API (OpenStreetMap ODbL POI Discovery)
    overpass_enabled: bool = True
    overpass_provider: str = "dresel_asia"
    overpass_base_url: str = "https://ovp.dresel.systems/api-as/interpreter"
    overpass_timeout_seconds: float = 30.0
    overpass_search_default_radius: int = 5000
    overpass_search_max_radius: int = 10000
    overpass_max_results: int = 100
    overpass_cache_ttl_seconds: int = 86400
    overpass_max_parallel_requests: int = 2
    overpass_user_agent: str = "AutoInsureAI/1.0"

    # Demo Account Seeding (Disabled by default; never enable in production)
    demo_seed_enabled: bool = False

    # Cloudflare Turnstile Server-Side Siteverify
    turnstile_secret_key: str = ""
    turnstile_allowed_hostnames: str = "autolnsure-al.vercel.app,localhost,127.0.0.1"
    turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    turnstile_timeout_seconds: float = 8.0

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def effective_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        base = self.supabase_url.rstrip("/")
        return f"{base}/auth/v1/.well-known/jwks.json"

    @property
    def effective_jwt_issuer(self) -> str:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer
        base = self.supabase_url.rstrip("/")
        return f"{base}/auth/v1"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    if settings.app_env != "production" and settings.payment_gateway_mode == "razorpay_live":
        raise RuntimeError("razorpay_live payment mode is strictly prohibited outside production.")
    if settings.app_env in {"staging", "production"}:
        if settings.enable_demo_accounts:
            raise RuntimeError(f"enable_demo_accounts cannot be true in {settings.app_env}.")
        if settings.test_jwt_public_key_pem:
            raise RuntimeError(f"test_jwt_public_key_pem cannot be configured in {settings.app_env}.")
    if settings.app_env == "production":
        if "localhost" in settings.allowed_origins or "127.0.0.1" in settings.allowed_origins:
            raise RuntimeError("Localhost origins are prohibited in production.")
        if "localhost" in settings.supabase_url or "127.0.0.1" in settings.supabase_url or settings.supabase_url == "https://example.supabase.co":
            raise RuntimeError("Production supabase_url must be a valid hosted Supabase URL.")
        if not settings.supabase_service_role_key:
            raise RuntimeError("Production supabase_service_role_key must be configured.")
        if "change-in-production" in settings.policy_ref_hmac_key or not settings.policy_ref_encryption_key:
            raise RuntimeError("Production security keys must be explicitly configured.")
        if settings.policy_verification_provider == "sandbox_fixture":
            raise RuntimeError("sandbox_fixture policy provider cannot run in production.")
        if settings.avatar_storage_backend == "local_dev":
            raise RuntimeError("local_dev avatar storage cannot run in production.")
        if "change-in-production" in settings.avatar_signing_secret:
            raise RuntimeError("Production avatar_signing_secret must be explicitly configured.")
        if settings.document_storage_backend == "local_dev":
            raise RuntimeError("local_dev document storage cannot run in production.")
        if "change-in-production" in settings.document_signing_secret:
            raise RuntimeError("Production document_signing_secret must be explicitly configured.")
        if settings.insurance_provider_mode == "sandbox_fixture":
            raise RuntimeError("sandbox_fixture insurance provider cannot run in production.")
        if "change-in-production" in settings.internal_service_token:
            raise RuntimeError("Production internal_service_token must be explicitly configured.")
        if not settings.notification_webhook_secret or "dev-only" in settings.notification_webhook_secret:
            raise RuntimeError("Production notification_webhook_secret must be explicitly configured.")
        if settings.payment_gateway_mode == "razorpay_test":
            raise RuntimeError("razorpay_test payment mode cannot run in production.")
        if settings.payment_gateway_mode == "razorpay_live":
            if (
                not settings.razorpay_live_key_id.startswith("rzp_live_")
                or not settings.razorpay_live_key_secret
                or "change-in-production" in settings.razorpay_live_key_secret
                or not settings.razorpay_webhook_secret
                or "change-in-production" in settings.razorpay_webhook_secret
            ):
                raise RuntimeError("Production Razorpay Live credentials and webhook secret must be explicitly configured.")
    if settings.payment_gateway_mode == "razorpay_test" and settings.razorpay_test_key_id.startswith("rzp_live_"):
        raise RuntimeError("Live Razorpay key cannot be used in razorpay_test mode.")
    if settings.avatar_signed_url_ttl_seconds > 300:
        raise RuntimeError("avatar_signed_url_ttl_seconds must not exceed 300 seconds.")
    if settings.document_signed_url_ttl_seconds > 300:
        raise RuntimeError("document_signed_url_ttl_seconds must not exceed 300 seconds.")
    return settings
