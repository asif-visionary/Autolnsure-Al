export type DocumentCategory =
  | "policy_pdf"
  | "policy_schedule"
  | "policy_endorsement"
  | "renewal_document"
  | "rc_book"
  | "purchase_invoice"
  | "fir_police_report"
  | "accident_report"
  | "repair_estimate"
  | "garage_invoice"
  | "surveyor_report"
  | "accident_photo"
  | "damage_photo"
  | "supporting_document";

export interface DocumentSummary {
  id: string;
  claim_id: string | null;
  vehicle_id: string | null;
  policy_id: string | null;
  document_type: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  page_count: number | null;
  upload_status: string;
  processing_status: string;
  verification_status: string;
  malware_scan_status: string;
  predicted_document_type: string | null;
  classification_confidence: number | null;
  classification_mismatch: boolean;
  retention_locked: boolean;
  uploaded_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  items: DocumentSummary[];
  total_items: number;
  page: number;
  page_size: number;
}

export interface DocumentProcessingJob {
  id: string;
  document_id: string;
  job_type: string;
  processing_status: string;
  attempt_count: number;
  maximum_attempts: number;
  queued_at: string;
  started_at: string | null;
  completed_at: string | null;
  failure_category: string | null;
  safe_error_message: string | null;
}

export interface DocumentExtractedField {
  id: string;
  field_name: string;
  extracted_value: string | null;
  data_type: string;
  confidence: number;
  page_number: number;
  bounding_coordinates: number[][] | null;
  extraction_method: string;
  validation_status: string;
  review_status: string;
}

export interface DocumentExtractedData {
  document_id: string;
  ocr_provider: string | null;
  model_version: string | null;
  language: string | null;
  page_count: number | null;
  mean_confidence: number | null;
  processing_duration_ms: number | null;
  extracted_text_redacted: string | null;
  pages_metadata: Array<Record<string, unknown>>;
  fields: DocumentExtractedField[];
}

export interface DocumentVerificationCheck {
  id: string;
  verification_type: string;
  verification_status: string;
  validation_rule: string;
  result_summary: string;
  source_reference: string | null;
  created_at: string;
}

export interface DocumentVerificationStatus {
  document_id: string;
  overall_verification_status: string;
  classification_mismatch: boolean;
  predicted_document_type: string | null;
  checks: DocumentVerificationCheck[];
}

export interface ClaimDocumentRequirementItem {
  id: string;
  requirement_type: string;
  title: string;
  description: string;
  reason: string;
  required: boolean;
  status: string;
  source_rule: string;
  linked_document_id: string | null;
  satisfied_at: string | null;
}

export interface ClaimDocumentChecklist {
  claim_id: string;
  missing_required_count: number;
  satisfied_required_count: number;
  total_required_count: number;
  items: ClaimDocumentRequirementItem[];
}

export interface ClaimPredictionFactor {
  feature_name: string;
  customer_label: string;
  direction: string;
  magnitude_inr: number;
}

export interface ClaimPrediction {
  prediction_id: string;
  claim_id: string;
  prediction_status: string;
  predicted_amount_paise: number | null;
  lower_estimate_paise: number | null;
  upper_estimate_paise: number | null;
  currency: string;
  model_version: string | null;
  algorithm: string | null;
  is_stale: boolean;
  predicted_at: string | null;
  created_at: string;
  customer_readable_summary: string;
  disclaimer: string;
  explanation_method: string | null;
  explanation_status: string | null;
  top_factors: ClaimPredictionFactor[];
}
