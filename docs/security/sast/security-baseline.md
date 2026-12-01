# Security Baseline

- Zero Critical or High SAST findings in `backend/app/` or `frontend/src/`.
- Zero `dangerouslySetInnerHTML`, `innerHTML`, `eval()`, or `document.write()` calls in `frontend/src/`.
- Zero runtime `assert` statements in `backend/app/` (`ruff check --select S app` passes).
- All `.env` files and `reports/` machine-readable artifacts excluded in `.gitignore`.
- Server-side JWKS JWT verification (`RS256`/`ES256`), `auth.uid()` RLS policies, and HMAC webhook verification enforced.
