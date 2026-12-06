export interface AssessmentReviewSectionItem {
  id: string;
  review_category: string;
  review_status: string;
  findings: string;
  observations: string;
  checklist: Record<string, unknown>;
  updated_at: string;
}

export interface AssessmentAmendmentItem {
  id: string;
  assessment_id: string;
  author_user_id: string;
  amendment_reason: string;
  amendment_notes: string;
  recommended_outcome: string | null;
  created_at: string;
}

export interface MotorClaimAssessmentItem {
  id: string;
  assessment_reference: string;
  claim_id: string;
  author_user_id: string;
  assigned_staff_assignment_id: string | null;
  assessment_version: number;
  review_category: string;
  assessment_status: string;
  assessment_outcome: string;
  assessment_summary: string;
  key_findings: string;
  supporting_evidence_summary: string;
  unresolved_issues: string;
  missing_information: string;
  risk_discrepancy_observations: string;
  recommended_next_action: string;
  recommended_assessment_paise: number | null;
  recommended_assessment_basis: string | null;
  currency: string;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
  reviews: AssessmentReviewSectionItem[];
  amendments: AssessmentAmendmentItem[];
}

export interface MotorClaimAssessmentWorkspaceData {
  claim_overview: {
    claim_id: string;
    claim_reference: string;
    submitted_at: string | null;
    customer_reference: string;
    claim_status: string;
    assignment_status: string;
    incident_date: string | null;
    incident_category: string;
    description: string;
  };
  vehicle_info: {
    registration_number: string | null;
    make: string | null;
    model: string | null;
    vehicle_category: string | null;
    manufacturing_year: number | null;
    fuel_type: string | null;
    vin_masked: string | null;
  };
  policy_info: {
    policy_number_masked: string | null;
    insurer_name: string | null;
    policy_type: string | null;
    status: string | null;
    effective_from: string | null;
    effective_to: string | null;
    valid_on_incident_date: boolean;
    idv_paise: number | null;
    compulsory_deductible_paise: number | null;
    voluntary_deductible_paise: number | null;
  };
  incident_details: Record<string, unknown>;
  documents_and_ocr: {
    id: string;
    document_type: string;
    original_filename: string;
    ocr_status: string;
    verification_status: string;
    ocr_confidence: number | null;
    raw_ocr_text_redacted: string | null;
    extracted_fields: {
      id: string;
      field_name: string;
      extracted_value: string | null;
      confidence: number;
      validation_status: string;
      review_status: string;
    }[];
  }[];
  ml_assessment: Record<string, unknown>;
  fraud_investigation: {
    id: string;
    investigation_reference: string;
    analyst_name: string;
    investigation_status: string;
    is_incomplete: boolean;
    submitted_notes: {
      id: string;
      note_category: string;
      investigation_summary: string;
      recommended_next_action: string;
      created_at: string;
    }[];
    outcome: {
      outcome_type: string;
      outcome_summary: string;
      submitted_at: string;
    } | null;
  } | null;
  financial_summary: {
    customer_estimated_amount_paise: number | null;
    predicted_claim_amount_paise: number | null;
    estimated_reserve_paise: number | null;
    policy_idv_paise: number | null;
    compulsory_deductible_paise: number | null;
    notice: string;
  };
  current_assessment: MotorClaimAssessmentItem | null;
  assessment_history: MotorClaimAssessmentItem[];
}

export interface AdminMotorAssessmentsOverview {
  metrics: {
    draft: number;
    submitted: number;
    returned: number;
    completed: number;
  };
  assessments: {
    id: string;
    assessment_reference: string;
    claim_id: string;
    claim_reference: string;
    author_user_id: string;
    author_name: string | null;
    assessment_version: number;
    assessment_status: string;
    assessment_outcome: string;
    submitted_at: string | null;
    updated_at: string;
  }[];
}
