import datetime
from sqlalchemy import (
    Boolean,
    Column,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class TimestampSoftDeleteMixin:
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False
    )
    is_deleted = Column(Boolean, default=False, nullable=False)


# 1. users
class User(Base, TimestampSoftDeleteMixin):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    phone = Column(String(32), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_email_verified = Column(Boolean, default=False, nullable=False)
    is_phone_verified = Column(Boolean, default=False, nullable=False)
    google_oauth_sub = Column(String(255), unique=True, nullable=True)
    # Password sign-in lockout: reset on success, set when LOGIN_MAX_FAILED_ATTEMPTS is reached.
    failed_login_attempts = Column(Integer, default=0, server_default="0", nullable=False)
    locked_until = Column(DateTime, nullable=True)


# 2. roles
class Role(Base, TimestampSoftDeleteMixin):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=True)


# 3. permissions
class Permission(Base, TimestampSoftDeleteMixin):
    __tablename__ = "permissions"
    id = Column(Integer, primary_key=True)
    code = Column(String(128), unique=True, nullable=False, index=True)
    module = Column(String(64), nullable=False)
    description = Column(String(255), nullable=True)


# 4. user_roles
class UserRole(Base, TimestampSoftDeleteMixin):
    __tablename__ = "user_roles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)


# 5. customer_profiles
class CustomerProfile(Base, TimestampSoftDeleteMixin):
    __tablename__ = "customer_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    company_name = Column(String(255), nullable=False)
    gst_number = Column(String(32), nullable=True, index=True)
    industry = Column(String(128), nullable=True)
    billing_address = Column(Text, nullable=True)
    city = Column(String(128), default="Pune")


# 6. vendor_profiles
class VendorProfile(Base, TimestampSoftDeleteMixin):
    __tablename__ = "vendor_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name = Column(String(255), nullable=False, index=True)
    gst_number = Column(String(32), nullable=True, index=True)
    pan_number = Column(String(20), nullable=True)
    pmc_license_no = Column(String(128), nullable=True)
    verification_status = Column(
        String(32), default="Pending Verification", nullable=False, index=True
    )  # Pending Verification, Under Review, Approved, Rejected, Suspended
    commission_rate = Column(Float, default=0.08, nullable=False)
    headquarters_city = Column(String(128), default="Pune")


# 7. vendor_documents
class VendorDocument(Base, TimestampSoftDeleteMixin):
    __tablename__ = "vendor_documents"
    id = Column(Integer, primary_key=True)
    vendor_id = Column(Integer, ForeignKey("vendor_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    document_type = Column(String(64), nullable=False)  # GST, PMC_PERMIT, STRUCTURAL_SAFETY
    s3_key = Column(String(512), nullable=False)
    verification_status = Column(String(32), default="Pending Verification", nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)


# 8. cities
class City(Base, TimestampSoftDeleteMixin):
    __tablename__ = "cities"
    id = Column(Integer, primary_key=True)
    name = Column(String(128), unique=True, nullable=False, index=True)
    state = Column(String(128), default="Maharashtra", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


# 9. areas
class Area(Base, TimestampSoftDeleteMixin):
    __tablename__ = "areas"
    id = Column(Integer, primary_key=True)
    city_id = Column(Integer, ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False, index=True)
    zone_code = Column(String(64), nullable=True)
    center_lat = Column(Float, nullable=True)
    center_lng = Column(Float, nullable=True)
    __table_args__ = (UniqueConstraint("city_id", "name", name="uq_city_area_name"),)


# 10. media_categories
class MediaCategory(Base, TimestampSoftDeleteMixin):
    __tablename__ = "media_categories"
    id = Column(Integer, primary_key=True)
    slug = Column(String(128), unique=True, nullable=False, index=True)
    name = Column(String(128), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    is_digital = Column(Boolean, default=False, nullable=False)
    typical_lead_days = Column(Integer, default=7, nullable=False)


# 11. media_assets
class MediaAsset(Base, TimestampSoftDeleteMixin):
    __tablename__ = "media_assets"
    id = Column(Integer, primary_key=True)
    asset_code = Column(String(64), unique=True, nullable=False, index=True)
    vendor_id = Column(Integer, ForeignKey("vendor_profiles.id"), nullable=False, index=True)
    city_id = Column(Integer, ForeignKey("cities.id"), nullable=False, index=True)
    area_id = Column(Integer, ForeignKey("areas.id"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("media_categories.id"), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    format_type = Column(String(32), nullable=False, index=True)  # FL, NL, BL, LED
    is_digital = Column(Boolean, default=False, nullable=False, index=True)
    width_ft = Column(Float, nullable=False)
    height_ft = Column(Float, nullable=False)
    quantity = Column(Integer, default=1, nullable=False)
    area_sqft = Column(Float, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    verification_status = Column(
        String(32), default="Pending Verification", nullable=False, index=True
    )  # Pending Verification, Under Review, Approved, Rejected, Suspended
    municipal_permit_expires_at = Column(Date, nullable=True, index=True)
    structural_certificate_expires_at = Column(Date, nullable=True, index=True)
    is_demo_data = Column(Boolean, default=True, nullable=False)
    remark = Column(String(255), nullable=True)
    __table_args__ = (Index("ix_media_assets_area_status", "area_id", "verification_status"),)


# 12. media_images
class MediaImage(Base, TimestampSoftDeleteMixin):
    __tablename__ = "media_images"
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    s3_url = Column(String(512), nullable=False)
    caption = Column(String(255), nullable=True)
    is_primary = Column(Boolean, default=False, nullable=False)


# 13. media_availability
class MediaAvailability(Base, TimestampSoftDeleteMixin):
    __tablename__ = "media_availability"
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    available_from = Column(Date, nullable=False, index=True)
    available_to = Column(Date, nullable=True, index=True)
    is_immediate = Column(Boolean, default=False, nullable=False)
    status = Column(String(32), default="Available", nullable=False)  # Available, Held, Booked, Blocked


# 14. media_pricing
class MediaPricing(Base, TimestampSoftDeleteMixin):
    __tablename__ = "media_pricing"
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), unique=True, nullable=False)
    display_cost_monthly = Column(Numeric(12, 2), nullable=False)
    installation_charge = Column(Numeric(12, 2), default=0, nullable=False)
    printing_charge = Column(Numeric(12, 2), default=0, nullable=False)
    production_charge = Column(Numeric(12, 2), default=0, nullable=False)
    min_booking_days = Column(Integer, default=30, nullable=False)
    currency = Column(String(8), default="INR", nullable=False)


# 15. campaigns
class Campaign(Base, TimestampSoftDeleteMixin):
    __tablename__ = "campaigns"
    id = Column(Integer, primary_key=True)
    campaign_code = Column(String(64), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    objective = Column(String(128), nullable=False)
    target_audience = Column(String(255), nullable=True)
    preferred_city = Column(String(128), default="Pune", nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    budget_inr = Column(Numeric(14, 2), nullable=False)
    status = Column(String(32), default="Draft", nullable=False, index=True)


# 16. campaign_assets
class CampaignAsset(Base, TimestampSoftDeleteMixin):
    __tablename__ = "campaign_assets"
    id = Column(Integer, primary_key=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    duration_months = Column(Integer, default=1, nullable=False)
    __table_args__ = (UniqueConstraint("campaign_id", "asset_id", name="uq_campaign_asset"),)


# 17. enquiries
class Enquiry(Base, TimestampSoftDeleteMixin):
    __tablename__ = "enquiries"
    id = Column(Integer, primary_key=True)
    enquiry_code = Column(String(64), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True)
    asset_code = Column(String(64), nullable=True, index=True)
    contact_name = Column(String(255), nullable=False)
    contact_email = Column(String(255), nullable=False)
    contact_phone = Column(String(32), nullable=False)
    company_name = Column(String(255), nullable=True)
    message = Column(Text, nullable=True)
    requested_start = Column(Date, nullable=True)
    requested_end = Column(Date, nullable=True)
    estimate_total_inr = Column(Numeric(14, 2), nullable=True)
    estimate_snapshot = Column(JSON, nullable=True)
    status = Column(String(32), default="Enquiry Submitted", nullable=False, index=True)
    source = Column(String(32), default="public", nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_by_role = Column(String(64), nullable=True)


# 18. quotations
class Quotation(Base, TimestampSoftDeleteMixin):
    __tablename__ = "quotations"
    id = Column(Integer, primary_key=True)
    quotation_number = Column(String(64), unique=True, nullable=False, index=True)
    enquiry_id = Column(Integer, ForeignKey("enquiries.id"), nullable=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    prepared_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    subtotal_display = Column(Numeric(14, 2), nullable=False)
    installation_total = Column(Numeric(14, 2), nullable=False)
    printing_total = Column(Numeric(14, 2), nullable=False)
    additional_services_total = Column(Numeric(14, 2), default=0, nullable=False)
    platform_commission = Column(Numeric(14, 2), nullable=False)
    taxable_amount = Column(Numeric(14, 2), nullable=False)
    gst_amount = Column(Numeric(14, 2), nullable=False)
    grand_total = Column(Numeric(14, 2), nullable=False)
    valid_until = Column(Date, nullable=False)
    status = Column(String(32), default="Quotation Sent", nullable=False, index=True)


# 19. quotation_items
class QuotationItem(Base, TimestampSoftDeleteMixin):
    __tablename__ = "quotation_items"
    id = Column(Integer, primary_key=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id"), nullable=False)
    duration_months = Column(Integer, default=1, nullable=False)
    monthly_rate = Column(Numeric(12, 2), nullable=False)
    installation_charge = Column(Numeric(12, 2), nullable=False)
    printing_charge = Column(Numeric(12, 2), nullable=False)
    line_total = Column(Numeric(14, 2), nullable=False)


# 20. bookings
class Booking(Base, TimestampSoftDeleteMixin):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True)
    booking_code = Column(String(64), unique=True, nullable=False, index=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id"), nullable=False, index=True)
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    status = Column(
        String(32), default="Draft", nullable=False, index=True
    )  # Draft, Enquiry Submitted, Quotation Pending, Quotation Sent, Awaiting Approval, Payment Pending, Confirmed, In Execution, Completed, Cancelled, Refund Pending, Refunded
    hold_expires_at = Column(DateTime, nullable=True)
    total_payable = Column(Numeric(14, 2), nullable=False)
    __table_args__ = (
        Index("ix_booking_asset_dates_status", "asset_id", "start_date", "end_date", "status"),
    )


# 21. booking_status_history
class BookingStatusHistory(Base, TimestampSoftDeleteMixin):
    __tablename__ = "booking_status_history"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status = Column(String(32), nullable=True)
    to_status = Column(String(32), nullable=False)
    changed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, nullable=True)


# 22. payments
class Payment(Base, TimestampSoftDeleteMixin):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # One row per booking. A campaign paid through one Razorpay order is split across its bookings, so the
    # provider ids live on campaign_order_requests and here only on single-booking payments.
    razorpay_order_id = Column(String(128), unique=True, nullable=True, index=True)
    razorpay_payment_id = Column(String(128), unique=True, nullable=True, index=True)
    razorpay_signature = Column(String(256), nullable=True)
    amount_inr = Column(Numeric(14, 2), nullable=False)
    status = Column(String(32), default="Created", nullable=False, index=True)  # Created, Verified, Failed
    idempotency_key = Column(String(128), unique=True, nullable=False)
    payment_method = Column(String(24), nullable=True)  # CASH, BANK_TRANSFER, RAZORPAY
    provider_reference = Column(String(128), nullable=True)
    campaign_order_id = Column(String(32), nullable=True, index=True)
    verified_at = Column(DateTime, nullable=True)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", name="fk_payments_verified_by"), nullable=True)


# 23. refunds
class Refund(Base, TimestampSoftDeleteMixin):
    __tablename__ = "refunds"
    id = Column(Integer, primary_key=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, index=True)
    razorpay_refund_id = Column(String(128), unique=True, nullable=True)
    amount_inr = Column(Numeric(14, 2), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(32), default="Refund Pending", nullable=False)  # Refund Pending, Processed, Failed
    campaign_order_id = Column(String(32), nullable=True, index=True)
    credit_note_number = Column(String(16), nullable=True)
    provider_reference = Column(String(128), nullable=True)
    requested_by_user_id = Column(Integer, ForeignKey("users.id", name="fk_refunds_requested_by"), nullable=True)
    processed_by_user_id = Column(Integer, ForeignKey("users.id", name="fk_refunds_processed_by"), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    __table_args__ = (UniqueConstraint("credit_note_number", name="uq_refunds_credit_note_number"),)


# 24. invoices
class Invoice(Base, TimestampSoftDeleteMixin):
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True)
    invoice_number = Column(String(64), unique=True, nullable=False, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    taxable_amount = Column(Numeric(14, 2), nullable=False)
    cgst_amount = Column(Numeric(14, 2), nullable=False)
    sgst_amount = Column(Numeric(14, 2), nullable=False)
    igst_amount = Column(Numeric(14, 2), default=0, server_default="0", nullable=False)
    total_amount = Column(Numeric(14, 2), nullable=False)
    payment_status = Column(String(32), default="Unpaid", nullable=False, index=True)
    pdf_s3_key = Column(String(512), nullable=True)
    financial_year = Column(String(16), nullable=True, index=True)
    place_of_supply_state_code = Column(String(2), nullable=True)
    customer_gstin = Column(String(15), nullable=True)
    supplier_gstin = Column(String(15), nullable=True)
    campaign_order_id = Column(String(32), nullable=True, index=True)
    __table_args__ = (
        Index("ix_invoices_created_payment_status", "created_at", "payment_status"),
        UniqueConstraint("payment_id", name="uq_invoices_payment"),
    )


class DocumentSequence(Base):
    """Per-financial-year GST document counters, allocated under a row lock inside the issuing transaction."""
    __tablename__ = "document_sequences"
    id = Column(Integer, primary_key=True)
    financial_year = Column(String(16), nullable=False)
    document_code = Column(String(8), nullable=False)  # INV, CRN
    last_value = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("financial_year", "document_code", name="uq_document_sequence_fy_code"),)


class BookingReview(Base, TimestampSoftDeleteMixin):
    """Verified review of a completed booking, with vendor reply and staff moderation."""
    __tablename__ = "booking_reviews"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id", ondelete="CASCADE", name="fk_booking_reviews_booking"), nullable=False)
    customer_id = Column(Integer, ForeignKey("users.id", name="fk_booking_reviews_customer"), nullable=False, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", name="fk_booking_reviews_asset"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)
    visibility_rating = Column(Integer, nullable=False)
    mounting_quality_rating = Column(Integer, nullable=False)
    title = Column(String(120), nullable=False)
    comment = Column(Text, nullable=False)
    status = Column(String(16), default="Published", nullable=False, index=True)  # Published, Hidden
    moderation_note = Column(Text, nullable=True)
    moderated_by_user_id = Column(Integer, ForeignKey("users.id", name="fk_booking_reviews_moderated_by"), nullable=True)
    vendor_reply = Column(Text, nullable=True)
    vendor_replied_at = Column(DateTime, nullable=True)
    __table_args__ = (
        UniqueConstraint("booking_id", name="uq_booking_reviews_booking"),
        CheckConstraint("rating BETWEEN 1 AND 5 AND visibility_rating BETWEEN 1 AND 5 AND mounting_quality_rating BETWEEN 1 AND 5",
                        name="ck_booking_reviews_ratings"),
    )


class UserSession(Base, TimestampSoftDeleteMixin):
    __tablename__ = "user_sessions"
    id = Column(Integer, primary_key=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    portal_scope = Column(String(32), nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)


class RefreshToken(Base, TimestampSoftDeleteMixin):
    __tablename__ = "refresh_tokens"
    id = Column(Integer, primary_key=True)
    session_id = Column(String(64), ForeignKey("user_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    consumed_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


class OTPVerification(Base, TimestampSoftDeleteMixin):
    __tablename__ = "otp_verifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    destination_hash = Column(String(128), nullable=False, index=True)
    purpose = Column(String(32), nullable=False)
    code_hash = Column(String(128), nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    attempts = Column(Integer, default=0, nullable=False)
    consumed_at = Column(DateTime, nullable=True)
    __table_args__ = (Index("ix_otp_destination_purpose_created", "destination_hash", "purpose", "created_at"),)


class RolePermission(Base, TimestampSoftDeleteMixin):
    __tablename__ = "role_permissions"
    id = Column(Integer, primary_key=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = Column(Integer, ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False, index=True)
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),)


class BackgroundTaskFailure(Base, TimestampSoftDeleteMixin):
    __tablename__ = "background_task_failures"
    id = Column(Integer, primary_key=True)
    task_id = Column(String(128), nullable=False, index=True)
    task_name = Column(String(128), nullable=False, index=True)
    payload_json = Column(Text, nullable=True)
    error_message = Column(Text, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    failed_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime, nullable=True)


class WebhookEvent(Base, TimestampSoftDeleteMixin):
    __tablename__ = "webhook_events"
    id = Column(Integer, primary_key=True)
    provider = Column(String(32), nullable=False, default="razorpay", index=True)
    event_id = Column(String(128), nullable=False, unique=True)
    payload_sha256 = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, default="Received", index=True)
    received_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    processed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)


# 25. campaign_execution
class CampaignExecution(Base, TimestampSoftDeleteMixin):
    __tablename__ = "campaign_execution"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    vendor_id = Column(Integer, ForeignKey("vendor_profiles.id"), nullable=False, index=True)
    installation_date = Column(Date, nullable=True)
    execution_status = Column(
        String(32), default="Scheduled", nullable=False
    )  # Scheduled, Mounted, Proof Uploaded, Admin Verified, Completed
    verified_by_admin_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime, nullable=True)


# 26. proof_of_display
class ProofOfDisplay(Base, TimestampSoftDeleteMixin):
    __tablename__ = "proof_of_display"
    id = Column(Integer, primary_key=True)
    execution_id = Column(
        Integer, ForeignKey("campaign_execution.id", ondelete="CASCADE"), nullable=False, index=True
    )
    photo_s3_url = Column(String(512), nullable=False)
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)
    captured_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    admin_approved = Column(Boolean, default=False, nullable=False)


# 27. portfolios
class Portfolio(Base, TimestampSoftDeleteMixin):
    __tablename__ = "portfolios"
    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    client_name = Column(String(255), nullable=False)
    category = Column(String(64), nullable=False, index=True)  # OOH, DOOH, Transit, Mall, Brand Activation, Events
    location = Column(String(255), nullable=False)
    media_format = Column(String(128), nullable=False)
    duration = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    verified_outcome = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)


# 28. case_studies
class CaseStudy(Base, TimestampSoftDeleteMixin):
    __tablename__ = "case_studies"
    id = Column(Integer, primary_key=True)
    slug = Column(String(128), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    client_requirements = Column(Text, nullable=False)
    campaign_objectives = Column(Text, nullable=False)
    media_strategy = Column(Text, nullable=False)
    selected_locations = Column(Text, nullable=False)
    campaign_execution_notes = Column(Text, nullable=False)
    results_and_measurements = Column(Text, nullable=False)
    is_template = Column(Boolean, default=True, nullable=False)


# 29. client_logos
class ClientLogo(Base, TimestampSoftDeleteMixin):
    __tablename__ = "client_logos"
    id = Column(Integer, primary_key=True)
    brand_name = Column(String(255), nullable=False)
    industry = Column(String(128), nullable=True)
    logo_s3_url = Column(String(512), nullable=False)
    is_placeholder = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=1, nullable=False)


# 30. testimonials
class Testimonial(Base, TimestampSoftDeleteMixin):
    __tablename__ = "testimonials"
    id = Column(Integer, primary_key=True)
    author_name = Column(String(255), nullable=False)
    author_role = Column(String(128), nullable=False)
    company_name = Column(String(255), nullable=False)
    quote_text = Column(Text, nullable=False)
    is_approved = Column(Boolean, default=True, nullable=False)
    is_placeholder = Column(Boolean, default=True, nullable=False)


# 31. notifications
class Notification(Base, TimestampSoftDeleteMixin):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(32), default="in_app", nullable=False)  # in_app, email, whatsapp, sms
    event_type = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)


# 32. support_tickets
class SupportTicket(Base, TimestampSoftDeleteMixin):
    __tablename__ = "support_tickets"
    id = Column(Integer, primary_key=True)
    ticket_code = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    subject = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(String(32), default="Normal", nullable=False)
    status = Column(String(32), default="Open", nullable=False, index=True)


# 33. audit_logs
class AuditLog(Base, TimestampSoftDeleteMixin):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_role = Column(String(64), nullable=False)
    action = Column(String(128), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False, index=True)
    entity_id = Column(String(64), nullable=False)
    ip_address = Column(String(64), nullable=True)
    metadata_json = Column(Text, nullable=True)


# 34. system_settings
class SystemSetting(Base, TimestampSoftDeleteMixin):
    __tablename__ = "system_settings"
    id = Column(Integer, primary_key=True)
    setting_key = Column(String(128), unique=True, nullable=False, index=True)
    setting_value = Column(Text, nullable=False)
    description = Column(String(255), nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)


class SalesBanner(Base, TimestampSoftDeleteMixin):
    """Approved promotion published to marketplace surfaces and owner reporting."""
    __tablename__ = "sales_banners"
    id = Column(Integer, primary_key=True)
    title = Column(String(180), nullable=False)
    location = Column(String(180), nullable=False)
    image_url = Column(String(1024), nullable=False)
    target_url = Column(String(1024), nullable=True)
    placement = Column(String(64), nullable=False, default="homepage")
    status = Column(String(24), nullable=False, default="Draft", index=True)
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)


class DeveloperIssue(Base, TimestampSoftDeleteMixin):
    """Internal product/operations issue submitted for developer triage."""
    __tablename__ = "developer_issues"
    id = Column(Integer, primary_key=True)
    issue_code = Column(String(32), unique=True, nullable=False, index=True)
    reporter_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(180), nullable=False)
    description = Column(Text, nullable=False)
    severity = Column(String(16), nullable=False, default="medium", index=True)
    status = Column(String(24), nullable=False, default="open", index=True)
    page_url = Column(String(1024), nullable=True)
    trace_id = Column(String(64), nullable=True, index=True)


# Public marketplace assets are currently supplied by the inventory adapter and
# use stable string codes. Keep a durable customer request snapshot independent
# of the legacy integer-FK Booking schema until inventory is fully DB-backed.
class CampaignOrderRequest(Base, TimestampSoftDeleteMixin):
    __tablename__ = "campaign_order_requests"
    id = Column(Integer, primary_key=True)
    order_id = Column(String(32), nullable=False)
    customer_subject = Column(String(255), nullable=False)
    idempotency_key = Column(String(64), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(32), default="REQUEST_RECEIVED", nullable=False)
    items_snapshot = Column(JSON, nullable=False)
    pricing_snapshot = Column(JSON, nullable=False)
    total_inr = Column(Numeric(14, 2), nullable=False)
    final_total_inr = Column(Numeric(14, 2), nullable=True)
    payment_method = Column(String(24), nullable=True)
    payment_status = Column(String(24), default="NOT_STARTED", nullable=False)
    payment_reference = Column(String(128), nullable=True)
    payment_review_note = Column(Text, nullable=True)
    payment_submitted_at = Column(DateTime, nullable=True)
    payment_verified_at = Column(DateTime, nullable=True)
    # Named to match migration 008 so a fresh `alembic upgrade head` (001 creates tables from these
    # models) does not end up with a second, unnamed foreign key on the same column.
    payment_verified_by_user_id = Column(Integer, ForeignKey("users.id", name="fk_campaign_order_payment_verified_by"), nullable=True)
    place_of_supply_state_code = Column(String(2), nullable=True)
    razorpay_order_id = Column(String(64), nullable=True)
    razorpay_payment_id = Column(String(64), nullable=True)
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_campaign_order_id"),
        UniqueConstraint("razorpay_order_id", name="uq_campaign_order_razorpay_order"),
        UniqueConstraint("razorpay_payment_id", name="uq_campaign_order_razorpay_payment"),
        UniqueConstraint("customer_subject", "idempotency_key", name="uq_campaign_order_customer_idempotency"),
        Index("ix_campaign_order_customer", "customer_subject"),
        Index("ix_campaign_order_start_date", "start_date"),
        Index("ix_campaign_order_end_date", "end_date"),
        Index("ix_campaign_order_status", "status"),
        Index("ix_campaign_order_customer_created", "customer_subject", "created_at"),
        CheckConstraint("end_date >= start_date", name="ck_campaign_order_dates"),
        CheckConstraint(
            "status IN ('REQUEST_RECEIVED', 'IN_REVIEW', 'QUOTATION_SENT', 'PAYMENT_REVIEW', 'PAYMENT_VERIFIED', 'DECLINED', 'CANCELLED')",
            name="ck_campaign_order_status",
        ),
        CheckConstraint(
            "payment_status IN ('NOT_STARTED', 'PENDING_REVIEW', 'VERIFIED', 'REJECTED')",
            name="ck_campaign_order_payment_status",
        ),
    )


# Tables introduced by the production-upgrade migration. These models keep
# metadata inspection and Alembic autogeneration aligned with the migrated DB.
class GSTCompanyConfig(Base):
    __tablename__ = "gst_company_config"
    id = Column(Integer, primary_key=True)
    legal_name = Column(String(255), nullable=False)
    gstin = Column(String(15), nullable=False)
    pan = Column(String(10), nullable=False)
    state_code = Column(String(2), nullable=False, server_default="27")
    financial_year = Column(String(16), nullable=False)
    invoice_prefix = Column(String(16), nullable=False)


class HSNSACMapping(Base):
    __tablename__ = "hsn_sac_mappings"
    id = Column(Integer, primary_key=True)
    service_key = Column(String(64), unique=True, nullable=False)
    sac_code = Column(String(16), nullable=False)
    gst_rate = Column(Float, nullable=False)
    cess_rate = Column(Float, nullable=False, server_default="0")


class LEDScreenConfig(Base):
    __tablename__ = "led_screen_configs"
    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id"), unique=True, nullable=False)
    operating_hours_per_day = Column(Float, nullable=False)
    slot_duration_sec = Column(Integer, nullable=False)
    loop_duration_sec = Column(Integer, nullable=False)
    max_slots = Column(Integer, nullable=False)


class LEDSlotBooking(Base):
    __tablename__ = "led_slot_bookings"
    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    asset_id = Column(Integer, ForeignKey("media_assets.id"), nullable=False)
    slots_booked = Column(Integer, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)


class GSTDocument(Base):
    __tablename__ = "gst_documents"
    id = Column(Integer, primary_key=True)
    document_number = Column(String(64), unique=True, nullable=False)
    document_type = Column(String(64), nullable=False)
    financial_year = Column(String(16), nullable=False)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    is_immutable = Column(Boolean, nullable=False, server_default="true")
    s3_pdf_key = Column(String(512), nullable=False)


class MessageDeliveryLog(Base):
    __tablename__ = "message_delivery_logs"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    channel = Column(String(32), nullable=False)
    template_name = Column(String(128), nullable=False)
    idempotency_key = Column(String(128), unique=True, nullable=False)
    status = Column(String(64), nullable=False)
    retry_count = Column(Integer, nullable=False, server_default="0")
