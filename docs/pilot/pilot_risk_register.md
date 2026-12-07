# Pilot Risk Register — AutoInsure AI

| Risk ID | Description | Probability | Impact | Mitigation | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `PILOT-RSK-01` | Hosted environment / UAT sign-off incomplete | High | High | Keep pilot `PILOT_BLOCKED` until Staging deploy & UAT sign-off | Active Blocker |
| `PILOT-RSK-02` | Unverified outgoing financial payouts | Medium | Critical | Keep live payouts disabled; require maker-checker & Finance approval | Mitigated |
| `PILOT-RSK-03` | External alert delivery unconfigured | Medium | High | Wire SMTP/Slack/PagerDuty alerting before opening cohort | Active Blocker |
| `PILOT-RSK-04` | AI/OCR misinterpretation as final decision | Low | High | Enforce advisory boundaries & human verification gates | Mitigated |
