# Storage & Document Security — AutoInsure AI

- **Private Buckets:** `customer-avatars` and `customer-documents` block public access. `local_dev` storage backend is strictly forbidden in `staging` and `production` (`backend/app/core/config.py`).
- **Upload Quarantine & Validation:** Uploads enter `quarantine/{customer_id}/{document_id}` via short-lived presigned PUT URLs (`<= 300s`), undergo magic-byte validation (`JPEG`/`PNG`/`WebP`/`PDF`), PDF `/Encrypt` rejection, image pixel-dimension bounds, and fail-closed ClamAV `INSTREAM` scanning when enabled before moving to `verified/`.
- **Download Authorization:** Downloads require authenticated ownership (`customer_id == principal.user_id`) or authorised staff scope, and are served via short-lived signed URLs (`<= 300s` avatars, `<= 180s` documents) with `Cache-Control: private, no-store`.
