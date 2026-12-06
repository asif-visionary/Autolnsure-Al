export interface FraudInvestigationSummaryItem {
  id: string;
  investigation_reference: string;
  claim_id: string;
  claim_reference: string;
  fraud_assessment_id: string | null;
  assigned_analyst_id: string | null;
  assigned_analyst_name: string | null;
  risk_category: string;
  score_type: string;
  risk_score: number | null;
  model_version: string;
  investigation_priority: string;
  investigation_status: string;
  assignment_status: string;
  trigger_type: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface FraudInvestigationMetrics {
  my_active: number;
  new_count: number;
  under_investigation: number;
  additional_evidence_required: number;
  escalated: number;
  completed: number;
  unassigned: number;
}

export interface FraudInvestigationDashboardResponse {
  metrics: FraudInvestigationMetrics;
  investigations: FraudInvestigationSummaryItem[];
}

export interface FraudNoteItem {
  id: string;
  investigation_id: string;
  claim_reference: string;
  author_user_id: string;
  note_category: string;
  investigation_summary: string;
  observations: string;
  evidence_reviewed: string;
  identified_inconsistencies: string;
  potential_risk_indicators: string;
  supporting_document_refs: string[];
  additional_evidence_required: string;
  recommended_next_action: string;
  note_status: "draft" | "submitted" | "addendum";
  parent_note_id: string | null;
  is_ai_assisted_draft: boolean;
  save_status: string;
  created_at: string;
  updated_at: string;
}

export interface FraudEvidenceItem {
  id: string;
  investigation_id: string;
  claim_id: string;
  document_id: string | null;
  evidence_category: string;
  description: string;
  source_type: string;
  source_reference: string;
  added_by: string;
  created_at: string;
}

export interface FraudEventItem {
  id: string;
  investigation_id: string;
  actor_user_id: string;
  event_type: string;
  previous_status: string | null;
  new_status: string | null;
  reason: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface FraudOutcomeItem {
  id: string;
  investigation_id: string;
  analyst_user_id: string;
  outcome_type: string;
  outcome_summary: string;
  final_note_id: string | null;
  submitted_at: string;
}

export interface FraudInvestigationDetailResponse {
  investigation: FraudInvestigationSummaryItem;
  advisory_label: string;
  claim_info: {
    claim_reference: string | null;
    customer_reference: string | null;
    vehicle_registration: string | null;
    vehicle_make_model: string | null;
    policy_reference: string | null;
    incident_date: string | null;
    incident_location: string | null;
    incident_description: string | null;
    submitted_at: string | null;
    claim_status: string | null;
  };
  ml_fraud_assessment: {
    id: string;
    score_type: string;
    risk_score: number | null;
    risk_category: string;
    model_name: string;
    model_version: string;
    assessment_timestamp: string | null;
    indicators: string[];
    explanation_metadata: Record<string, unknown>;
    execution_status: string;
  } | null;
  prediction_and_reserve: {
    predicted_claim_amount_paise: number | null;
    prediction_model_version: string | null;
    prediction_status: string | null;
    estimated_reserve_paise: number | null;
    reserve_methodology_version: string | null;
    reserve_status: string | null;
    notice: string;
  };
  supporting_documents: {
    id: string;
    document_type: string;
    original_filename: string;
    verification_status: string;
    ocr_status: string;
    ocr_confidence: number | null;
    raw_ocr_text_redacted: string | null;
    extracted_fields: {
      field_name: string;
      extracted_value: string | null;
      confidence: number;
      validation_status: string;
      review_status: string;
    }[];
  }[];
  evidence: FraudEvidenceItem[];
  notes: FraudNoteItem[];
  events: FraudEventItem[];
  outcomes: FraudOutcomeItem[];
}

export interface FraudAssistantDraftResponse {
  investigation_id: string;
  advisory_label: string;
  provider: string;
  draft_summary: string;
  checklist: string[];
  clarification_questions: string[];
}
