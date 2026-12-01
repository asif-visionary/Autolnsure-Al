"""Responsive transactional Email & SMS templates for AutoInsure AI events."""

from __future__ import annotations

import html
from dataclasses import dataclass


@dataclass(frozen=True)
class RenderedTemplate:
    subject: str
    html_content: str
    text_content: str
    sms_content: str


_EVENT_COPY: dict[str, tuple[str, str]] = {
    "welcome": (
        "Welcome to AutoInsure AI",
        "Your customer account is active. Complete your profile and explore Motor, Health, and Life protection.",
    ),
    "security_alert": (
        "AutoInsure AI Security Alert",
        "A security-sensitive action occurred on your AutoInsure AI account. Review your security activity if this was not you.",
    ),
    "profile_reminder": (
        "Complete Your AutoInsure AI Profile",
        "Finish your onboarding details so claims, renewals, and policy documents stay up to date.",
    ),
    "policy_created": (
        "Policy Application Recorded",
        "Your insurance policy application has been recorded.",
    ),
    "policy_activated": (
        "Policy Activated",
        "Your insurance policy is now active in AutoInsure AI.",
    ),
    "policy_expiry_reminder": (
        "Policy Expiry Reminder",
        "Your insurance policy is approaching expiry. Renew on time to avoid coverage gaps.",
    ),
    "policy_renewal_reminder": (
        "Policy Renewal Reminder",
        "Your insurance policy is due for renewal soon.",
    ),
    "claim_submitted": (
        "Claim Submission Confirmed",
        "Your insurance claim has been registered and assigned for review.",
    ),
    "document_uploaded": (
        "Claim Document Received",
        "Your claim document upload has been verified and attached.",
    ),
    "additional_info_required": (
        "Additional Information Required for Claim",
        "Please upload the requested supporting details so our claims officer can continue reviewing your claim.",
    ),
    "claim_under_review": (
        "Claim Under Review",
        "Your claim is currently under review by an authorized AutoInsure AI claims officer.",
    ),
    "claim_approved": (
        "Claim Approved",
        "Your insurance claim has been approved after human verification.",
    ),
    "claim_rejected": (
        "Claim Decision Update",
        "A decision has been recorded on your claim. Sign in to view the full breakdown and grievance options.",
    ),
    "claim_settled": (
        "Claim Settlement Completed",
        "Your approved claim settlement has been processed.",
    ),
    "payment_initiated": (
        "Payment Initiated",
        "Your insurance payment order has been initiated.",
    ),
    "payment_succeeded": (
        "Payment Successful",
        "Your verified payment has been recorded by AutoInsure AI.",
    ),
    "payment_failed": (
        "Payment Failed",
        "Your recent payment attempt did not complete. Please retry safely from Payments.",
    ),
    "payment_receipt": (
        "Payment Receipt Available",
        "Your official payment receipt is ready in your AutoInsure AI dashboard.",
    ),
    "refund_processed": (
        "Refund Processed",
        "Your refund has been processed to your original payment method.",
    ),
    "support_created": (
        "Support Request Confirmed",
        "We have received your support or grievance ticket and assigned a reference ID.",
    ),
    "support_updated": (
        "Support Ticket Status Updated",
        "There is a status update on your AutoInsure AI support request.",
    ),
    "support_reply": (
        "New Response from AutoInsure AI Support",
        "Our support team has posted a response on your ticket.",
    ),
}


def render_notification_template(
    *,
    event_type: str,
    title: str,
    body: str,
    reference: str | None = None,
) -> RenderedTemplate:
    default_subject, default_intro = _EVENT_COPY.get(event_type, (title, body))
    subject = title.strip() or default_subject
    safe_title = html.escape(subject)
    safe_body = html.escape(body.strip() or default_intro)
    ref_line = f"<p style='color:#475569;font-size:13px;'>Reference: <strong>{html.escape(reference)}</strong></p>" if reference else ""

    html_content = (
        "<!doctype html><html><body style='font-family:Arial,sans-serif;background:#f8fafc;padding:24px;'>"
        "<div style='max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;padding:24px;'>"
        "<div style='font-size:14px;font-weight:700;color:#0f172a;margin-bottom:12px;'>AutoInsure AI</div>"
        f"<h2 style='font-size:18px;color:#0f172a;margin:0 0 12px 0;'>{safe_title}</h2>"
        f"<p style='font-size:14px;line-height:1.6;color:#334155;margin:0 0 12px 0;'>{safe_body}</p>"
        f"{ref_line}"
        "<hr style='border:none;border-top:1px solid #e2e8f0;margin:20px 0;' />"
        "<p style='font-size:12px;color:#64748b;margin:0;'>This is a transactional service notification from AutoInsure AI.</p>"
        "</div></body></html>"
    )
    text_content = f"AutoInsure AI — {subject}\n\n{body.strip() or default_intro}"
    if reference:
        text_content += f"\nReference: {reference}"
    sms_content = f"AutoInsure AI: {subject}. {body.strip() or default_intro}"[:300]
    return RenderedTemplate(
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        sms_content=sms_content,
    )
