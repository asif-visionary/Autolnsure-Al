# ADR-005: Payment Provider

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M08 (Payments & Premium Renewal)  

---

## Context
AutoInsure AI serves Indian motor insurance customers who expect frictionless UPI Intent (Google Pay, PhonePe, Paytm), Dynamic UPI QR codes on desktop, credit/debit cards, net banking, wallets, EMI options, instant receipts, and reliable refunds.

## Options Considered
1. **Razorpay** (Orders API, Standard Checkout, UPI Intent, Dynamic QR, Webhooks, Refunds)
2. **Stripe India** (Invite-only / restricted onboarding in India for domestic UPI/INR flows)
3. **Cashfree / PayU**

## Decision
Select **Razorpay** as the primary Indian payment gateway, abstracted behind an internal `PaymentGatewayAdapter` interface in the `payments` module.

## Reasons
- Mature native support for Indian **UPI Intent**, **Dynamic UPI QR** (`qr_codes` API with `close_by` and `qr_code.paid`), NetBanking, RuPay/Visa/Mastercard, Wallets, and EMI.
- Deterministic order-first workflow (`razorpay_order_id`), HMAC-SHA256 webhook signature verification (`X-Razorpay-Signature`), and full server-side Payment Fetch & Refund APIs.
- Zero setup fee; pay-per-transaction TDR pricing and full Test Mode sandbox prior to live activation.

## Trade-Offs
- **RBI KYC Gate:** Live mode and Dynamic QR/UPI Intent activation require completed Indian Business KYC (PAN, COI/GST, bank proof, signatory KYC).
- **Gateway Outages / Delayed Webhooks:** UPI apps occasionally delay settlement callbacks; requires automated reconciliation polling jobs against Razorpay Orders/Payments APIs.

## Security Considerations
- **PCI-DSS Scope Reduction:** Zero card/UPI credentials touch AutoInsure servers.
- **No Frontend Trust:** Client checkout callbacks only trigger `POST /api/v1/payments/verify`; authoritative state updates happen exclusively after verifying `HMAC-SHA256` signature AND cross-checking amount/currency (`INR`, paise) against `payment_orders`.
- Webhook endpoint reads exact raw request bytes before JSON parsing.

## Consequences
- `payment_orders`, `payments`, `payment_webhook_events`, `refunds`, and `receipts` tables are modeled around idempotent order/webhook reconciliation.
- Test vs. Live environment keys must be strictly isolated and verified at startup.
