# Pilot Financial Controls — AutoInsure AI

- **Mode Separation:** `config.py` blocks `razorpay_test` in `production` and `razorpay_live` outside `production`.
- **Safeguards:** Server-side `amount_paise` computation, dual checkout/HMAC webhook verification, `SELECT ... FOR UPDATE` refund locking, maker-checker settlement approval, and idempotent payout attempts.
- **Current Boundary:** Live outgoing claim payouts remain **disabled** until Finance authorization, RazorpayX/payout provider verification, and reconciliation sign-off are completed.
