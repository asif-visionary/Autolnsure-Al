# Motor ML Model Registry & Operations

- **Table:** `motor_ml_model_registry` (migration `20261206_0019_motor_ml_inference_tables.py`).
- **Security:** `model_loader.py` enforces flat filenames inside `settings.ml_models_dir` (rejecting path traversal) and verifies SHA-256 checksums before `joblib.load`.
- **Admin Controls:** `GET /api/v1/admin/ml/operations` and `PATCH /api/v1/admin/ml/registry/{registry_id}/status` (restricted to `admin.ai.manage`, audited in `staff_audit_logs`) allow administrators to monitor job counts, average duration, and activate/disable eligible models.
