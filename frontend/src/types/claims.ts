export interface ClaimSummaryItem {
  id: string;
  claim_number: string;
  vehicle_id: string;
  vehicle_display: string;
  policy_id: string;
  masked_policy_number: string;
  insurer_name: string;
  insurer_claim_reference: string | null;
  insurer_registration_status: string;
  insurer_registration_notice: string;
  claim_type: string;
  customer_status: string;
  accident_at: string;
  accident_timezone: string;
  accident_type: string;
  accident_city: string | null;
  accident_state: string | null;
  eligibility_evaluation_status: string;
  customer_estimated_amount_paise: number | null;
  currency: string;
  draft_step: number;
  version: number;
  has_pending_info_request: boolean;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ClaimListResponse {
  items: ClaimSummaryItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ClaimDamageItem {
  id: string;
  damage_category: string;
  damage_location: string;
  description: string;
  customer_estimated_repair_paise: number | null;
}

export interface ClaimDocumentItem {
  id: string;
  claim_id: string;
  evidence_category: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  submission_version: number;
  processing_status: string;
  verification_status: string;
  retention_locked: boolean;
  uploaded_at: string | null;
  created_at: string;
}

export interface ClaimDetailResponse {
  claim: ClaimSummaryItem;
  accident_description: string | null;
  accident_location_address: string | null;
  accident_postal_code: string | null;
  accident_country: string;
  latitude: number | null;
  longitude: number | null;
  location_consent_granted: boolean;
  circumstances: Record<string, unknown> | null;
  third_party_details: Record<string, unknown> | null;
  eligibility_notes: string | null;
  declaration_accepted: boolean;
  declaration_version: string | null;
  declaration_accepted_at: string | null;
  damages: ClaimDamageItem[];
  documents: ClaimDocumentItem[];
  open_info_requests_count: number;
}

export interface ClaimEventItem {
  id: string;
  event_type: string;
  previous_status: string | null;
  new_status: string | null;
  actor_type: string;
  description: string;
  source: string;
  provider_event_reference: string | null;
  created_at: string;
}

export interface ClaimInfoResponseRecord {
  id: string;
  response_text: string;
  attached_document_ids: string[];
  submission_version: number;
  review_status: string;
  submitted_at: string;
}

export interface ClaimInfoRequestItem {
  id: string;
  claim_id: string;
  request_reference: string;
  requested_by: string;
  request_description: string;
  requested_items: string[];
  due_at: string | null;
  status: string;
  created_at: string;
  closed_at: string | null;
  responses: ClaimInfoResponseRecord[];
}

export interface ClaimAssessmentItem {
  id: string;
  assessment_type: string;
  is_preliminary_ai: boolean;
  assessment_source: string;
  assessment_status: string;
  assessed_amount_paise: number | null;
  currency: string;
  summary_text: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface ClaimDecisionItem {
  id: string;
  decision_type: string;
  decided_by_type: string;
  authorized_source: string;
  customer_visible_reason: string | null;
  conditions_or_deductions: string | null;
  approved_amount_paise: number | null;
  currency: string;
  decision_reference: string | null;
  decision_date: string;
}

export interface ClaimSettlementItem {
  id: string;
  settlement_reference: string;
  gross_amount_paise: number;
  deductible_paise: number;
  other_deductions_paise: number;
  net_payable_paise: number;
  currency: string;
  settlement_method: string | null;
  settlement_status: string;
  payment_reference: string | null;
  paid_at: string | null;
  created_at: string;
}
