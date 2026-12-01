# Customer Support & Grievance Procedures

- **In-App Support & Grievances:** Customers submit tickets via `/support` and `/grievances` (`grievances_service.py`), receiving tracked reference IDs and status updates.
- **InsureMate AI Escalation:** AI assistant automatically recommends human handover for unresolved, disputed, or sensitive claim/underwriting queries.
- **Claims & Payments Support:** Claims officers review submitted Motor, Health, and Life claims via `/staff/dashboard`; payment disputes are reconciled against Razorpay Payment/Order IDs without manual DB edits.
