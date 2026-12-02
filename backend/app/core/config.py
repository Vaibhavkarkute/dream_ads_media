"""Validated process configuration. Production secrets must be injected at runtime."""

from __future__ import annotations

import secrets
from typing import Annotated
from urllib.parse import urlparse

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore", env_file=None)

    APP_NAME: str = "DreamsAdverstings"
    APP_ENV: str = Field(default="development", validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT"))
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:3000"
    JWT_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48), validation_alias=AliasChoices("JWT_SECRET_KEY", "SECRET_KEY"))
    JWT_REFRESH_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    QR_SIGNING_SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=15)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=7)
    DATABASE_URL: str = "sqlite:///./dreamsadverstings_local.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    AWS_REGION: str = "ap-south-1"
    AWS_S3_BUCKET_NAME: str = ""
    AWS_S3_PRESIGNED_EXPIRY_SECONDS: int = Field(default=600, ge=60, le=3600)
    RAZORPAY_MODE: str = "test"
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    WHATSAPP_API_URL: str = "https://graph.facebook.com"
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""
    WHATSAPP_OTP_TEMPLATE: str = ""
    OTP_SIGNING_SECRET: str = ""
    DEV_OTP_ECHO: bool = False
    DEV_OTP_BYPASS_CODE: str = ""
    ENABLE_PARTIAL_PAYMENTS: bool = False
    BOOKING_HOLD_MINUTES: int = Field(default=15, ge=1, le=30)
    BOOKING_HOLD_TTL_SECONDS: int = Field(default=900, ge=60, le=1800)
    # After a customer submits cash/bank payment for review, the media stays reserved for this
    # long so finance can reconcile it without the dates being re-sold. Unreviewed holds lapse after it.
    PAYMENT_REVIEW_HOLD_HOURS: int = Field(default=72, ge=1, le=168)
    # A customer paying online gets this long to finish Razorpay checkout before the dates lapse.
    ONLINE_PAYMENT_HOLD_MINUTES: int = Field(default=30, ge=5, le=120)
    PLATFORM_COMMISSION_RATE: float = Field(default=0.08, ge=0, le=1)
    GST_TAX_RATE: float = Field(default=0.18, ge=0, le=1)
    # Supplier identity printed on tax invoices and credit notes. COMPANY_GSTIN is required in production.
    COMPANY_LEGAL_NAME: str = "DreamsAdverstings"
    COMPANY_GSTIN: str = ""
    COMPANY_STATE_CODE: str = Field(default="27", pattern=r"^\d{2}$")
    COMPANY_ADDRESS: str = "Pune, Maharashtra"
    # GST Rule 46 caps invoice numbers at 16 characters: "<prefix>/<2627>/INV00001" leaves 2 for the prefix.
    GST_DOCUMENT_PREFIX: str = Field(default="DA", pattern=r"^[A-Z0-9]{1,2}$")
    # Password sign-in lockout (OTP challenges have their own attempt limits).
    LOGIN_MAX_FAILED_ATTEMPTS: int = Field(default=5, ge=3, le=20)
    LOGIN_LOCKOUT_MINUTES: int = Field(default=15, ge=1, le=1440)
    ALLOWED_UPLOAD_EXTENSIONS: list[str] = Field(default_factory=lambda: [".jpg", ".jpeg", ".png", ".webp", ".pdf", ".tif", ".tiff"])
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def split_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    def validate_production(self) -> None:
        if self.APP_ENV.lower() not in {"production", "prod"}:
            return
        if self.JWT_ALGORITHM != "HS256":
            raise RuntimeError("JWT_ALGORITHM must be HS256.")
        secrets_by_name = {
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY,
            "JWT_REFRESH_SECRET_KEY": self.JWT_REFRESH_SECRET_KEY,
            "QR_SIGNING_SECRET_KEY": self.QR_SIGNING_SECRET_KEY,
            "OTP_SIGNING_SECRET": self.OTP_SIGNING_SECRET,
            "RAZORPAY_KEY_ID": self.RAZORPAY_KEY_ID,
            "RAZORPAY_KEY_SECRET": self.RAZORPAY_KEY_SECRET,
            "RAZORPAY_WEBHOOK_SECRET": self.RAZORPAY_WEBHOOK_SECRET,
            "WHATSAPP_PHONE_NUMBER_ID": self.WHATSAPP_PHONE_NUMBER_ID,
            "WHATSAPP_ACCESS_TOKEN": self.WHATSAPP_ACCESS_TOKEN,
            "WHATSAPP_APP_SECRET": self.WHATSAPP_APP_SECRET,
            "WHATSAPP_OTP_TEMPLATE": self.WHATSAPP_OTP_TEMPLATE,
        }
        missing = [name for name, value in secrets_by_name.items() if not value.strip()]
        if missing:
            raise RuntimeError("Production configuration is missing required secret values: " + ", ".join(missing))
        for name in ("JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY", "QR_SIGNING_SECRET_KEY", "OTP_SIGNING_SECRET"):
            if len(secrets_by_name[name]) < 32:
                raise RuntimeError(f"{name} must contain at least 32 characters in production.")
        signing_keys = [self.JWT_SECRET_KEY, self.JWT_REFRESH_SECRET_KEY, self.QR_SIGNING_SECRET_KEY, self.OTP_SIGNING_SECRET]
        if len(set(signing_keys)) != len(signing_keys):
            raise RuntimeError("JWT, refresh, QR, and OTP signing secrets must all be independent.")

        db_url = urlparse(self.DATABASE_URL)
        if db_url.scheme not in {"postgresql", "postgresql+psycopg2"} or not db_url.hostname:
            raise RuntimeError("Production DATABASE_URL must point to PostgreSQL.")
        if db_url.password is not None and len(db_url.password) < 20:
            raise RuntimeError("Production database passwords must contain at least 20 characters.")
        if not self.AWS_S3_BUCKET_NAME:
            raise RuntimeError("Production requires AWS_S3_BUCKET_NAME.")
        if not self.CORS_ALLOWED_ORIGINS or "*" in self.CORS_ALLOWED_ORIGINS:
            raise RuntimeError("Production CORS_ALLOWED_ORIGINS must enumerate trusted origins.")
        frontend_origin = urlparse(self.FRONTEND_URL)
        if frontend_origin.scheme != "https" or not frontend_origin.netloc or frontend_origin.path not in {"", "/"}:
            raise RuntimeError("Production FRONTEND_URL must be an HTTPS origin.")
        for origin in self.CORS_ALLOWED_ORIGINS:
            parsed = urlparse(origin)
            if parsed.scheme != "https" or not parsed.netloc:
                raise RuntimeError("All production CORS origins must use HTTPS.")
        if self.RAZORPAY_MODE.lower() != "live":
            raise RuntimeError("Production RAZORPAY_MODE must be live.")
        if not 60 <= self.BOOKING_HOLD_TTL_SECONDS <= 1800:
            raise RuntimeError("BOOKING_HOLD_TTL_SECONDS must be 60–1800 seconds.")
        from app.services.gst_billing_service import normalize_gstin

        try:
            gstin = normalize_gstin(self.COMPANY_GSTIN)
        except ValueError as exc:
            raise RuntimeError(f"COMPANY_GSTIN is invalid: {exc}") from None
        if not gstin:
            raise RuntimeError("Production requires COMPANY_GSTIN to issue GST tax invoices.")
        if gstin[:2] != self.COMPANY_STATE_CODE:
            raise RuntimeError("COMPANY_STATE_CODE must match the first two digits of COMPANY_GSTIN.")


settings = Settings()
