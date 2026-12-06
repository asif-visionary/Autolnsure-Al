export interface StaffProfileData {
  user_id: string;
  employee_code: string;
  full_name: string;
  work_email: string | null;
  role: string;
  role_display_name: string;
  department_id: string | null;
  department_name: string | null;
  designation_title: string | null;
  insurance_scope: string;
  employment_status: string;
  account_status: string;
  underwriting_authority_limit_paise: number;
  claims_authority_limit_paise: number;
  mfa_required: boolean;
  mfa_enrolled: boolean;
  aal: string;
  permissions: string[];
  allowed_modules: string[];
  last_login_at: string | null;
}

export interface StaffNotificationItem {
  id: string;
  category: string;
  title: string;
  body: string;
  severity: "info" | "warning" | "urgent";
  related_entity_type: string | null;
  related_entity_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface StaffTaskItem {
  id: string;
  task_reference: string;
  assigned_to_id: string | null;
  assigned_to_name: string | null;
  supervisor_id: string | null;
  insurance_type: "motor" | "health" | "life" | "general";
  task_category: string;
  related_entity_type: string;
  related_entity_id: string | null;
  related_reference: string;
  priority: "low" | "medium" | "high" | "urgent";
  title: string;
  description: string;
  status:
    | "new"
    | "assigned"
    | "in_progress"
    | "waiting_for_documents"
    | "escalated"
    | "completed"
    | "cancelled";
  assigned_at: string | null;
  due_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffInternalNoteItem {
  id: string;
  entity_type: string;
  entity_id: string;
  author_id: string;
  visibility: string;
  note_text: string;
  created_at: string;
}

export interface StaffTaskDetail {
  task: StaffTaskItem;
  events: {
    id: string;
    actor_id: string;
    event_type: string;
    from_status: string | null;
    to_status: string | null;
    note: string;
    created_at: string;
  }[];
  notes: StaffInternalNoteItem[];
}

export interface StaffClaimQueueItem {
  id: string;
  insurance_type: "motor" | "health" | "life";
  claim_reference: string;
  customer_id: string;
  policy_id: string;
  accident_type: string;
  internal_status: string;
  customer_status: string;
  customer_estimated_amount_paise: number | null;
  latest_prediction_paise: number | null;
  fraud_review_flagged: boolean;
  submitted_at: string | null;
  created_at: string;
}

export interface StaffClaimDetail {
  id: string;
  insurance_type: "motor" | "health" | "life";
  claim_reference: string;
  customer_id: string;
  customer_name: string | null;
  policy_id: string;
  policy_number_masked: string | null;
  internal_status: string;
  customer_status: string;
  summary_details: Record<string, unknown>;
  financial_details: Record<string, unknown>;
  advisory_ai_estimate: Record<string, unknown> | null;
  fraud_indicator: Record<string, unknown> | null;
  documents: {
    id: string;
    document_type: string;
    filename: string;
    verification_status?: string;
    processing_status?: string;
    ocr_status?: string;
  }[];
  timeline: {
    event_type: string;
    previous_status?: string | null;
    new_status: string;
    description?: string;
    created_at: string;
  }[];
  notes: StaffInternalNoteItem[];
  audit_trail: StaffActivityItem[];
}

export interface StaffApplicationSummary {
  id: string;
  application_reference: string;
  customer_id: string;
  customer_name: string | null;
  insurance_type: "motor" | "health" | "life";
  product_name: string;
  coverage_amount_paise: number;
  application_date: string;
  status: string;
  assigned_underwriter_id: string | null;
}

export interface StaffDocumentQueueItem {
  id: string;
  customer_id: string;
  claim_id: string | null;
  policy_id: string | null;
  document_type: string;
  original_filename: string;
  mime_type: string;
  verification_status: string;
  ocr_status: string;
  ocr_confidence: number | null;
  duplicate_alert: boolean;
  inconsistency_alert: boolean;
  created_at: string;
}

export interface StaffDocumentDetail {
  document: StaffDocumentQueueItem;
  extracted_fields: Record<string, string | null>;
  missing_fields: string[];
  inconsistency_reasons: string[];
  corrections: {
    id: string;
    requested_document_type: string | null;
    notes: string;
    status: string;
    created_at: string;
  }[];
  notes: StaffInternalNoteItem[];
}

export interface StaffDocumentReviewFieldItem {
  id: string;
  field_name: string;
  extracted_value: string | null;
  data_type: string;
  confidence: number;
  page_number: number;
  extraction_method: string;
  validation_status: string;
  review_status: string;
}

export interface StaffDocumentReviewResponse {
  document: StaffDocumentQueueItem;
  raw_ocr_text_redacted: string | null;
  ocr_provider: string | null;
  ocr_model_version: string | null;
  page_count: number | null;
  processing_duration_ms: number | null;
  fields: StaffDocumentReviewFieldItem[];
  missing_fields: string[];
  inconsistency_reasons: string[];
  corrections: {
    id: string;
    requested_document_type: string | null;
    notes: string;
    status: string;
    created_at: string;
  }[];
  notes: StaffInternalNoteItem[];
}

export interface StaffDocumentFieldReviewResponse {
  field: StaffDocumentReviewFieldItem;
  correction_recorded: boolean;
  message: string;
}

export interface FraudRiskItem {
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  risk_score: number;
  risk_category: string;
  model_version: string;
  scoring_method: string;
  detected_anomalies: string[];
  recommended_investigation_steps: string[];
  disclaimer: string;
}

export interface FraudCaseItem {
  id: string;
  case_reference: string;
  claim_id: string | null;
  insurance_type: string;
  claim_reference: string;
  risk_score: number;
  risk_category: string;
  model_version: string;
  scoring_method: string;
  indicators: string[];
  explanation_summary: string;
  status: string;
  assigned_investigator_id: string | null;
  outcome_summary: string | null;
  created_at: string;
  updated_at: string;
  disclaimer: string;
}

export interface StaffActivityItem {
  id: string;
  actor_id: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  outcome: string;
  created_at: string;
}

export interface StaffDashboardOverview {
  kpis: {
    assigned_tasks: number;
    pending_reviews: number;
    escalated_cases: number;
    completed_today: number;
  };
  assigned_tasks: StaffTaskItem[];
  pending_applications: StaffApplicationSummary[];
  recent_claims: StaffClaimQueueItem[];
  urgent_cases: StaffTaskItem[];
  document_queue: StaffDocumentQueueItem[];
  fraud_alerts: FraudRiskItem[];
  recent_activity: StaffActivityItem[];
  upcoming_deadlines: {
    task_id: string;
    task_reference: string;
    title: string;
    insurance_type: string;
    priority: string;
    status: string;
    due_at: string;
  }[];
}

export interface StaffCopilotResponse {
  run_id: string;
  assistant_domain: string;
  model_name: string;
  model_provider: string;
  response_summary: string;
  comparison_model_name: string | null;
  comparison_summary: string | null;
  tools_executed: { tool_name: string; status: string; summary: string }[];
  source_references: string[];
  requires_human_approval: boolean;
  human_approval_status: string;
  latency_ms: number;
  safety_notice: string;
}

export interface StaffCustomerSearchItem {
  id: string;
  display_name: string | null;
  city: string | null;
  state: string | null;
  preferred_language: string;
  account_status: string;
  policies_count: number;
  open_tickets_count: number;
}

export interface StaffSupportTicketItem {
  id: string;
  ticket_reference: string;
  customer_id: string;
  category: string;
  subject: string;
  status: string;
  priority: string;
  assigned_to_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffTransactionItem {
  id: string;
  customer_id: string;
  payment_status: string;
  amount_paise: number;
  currency: string;
  gateway_payment_id: string | null;
  method: string | null;
  created_at: string;
}

export interface StaffRefundItem {
  id: string;
  payment_id: string;
  customer_id: string;
  refund_amount_paise: number;
  refund_status: string;
  reason: string;
  authorized_by: string | null;
  created_at: string;
}

export interface SupervisorOverview {
  department_name: string | null;
  total_team_members: number;
  total_open_tasks: number;
  total_escalated_tasks: number;
  total_overdue_tasks: number;
  team_workload: {
    staff_id: string;
    full_name: string;
    role: string;
    department_name: string | null;
    open_tasks: number;
    escalated_tasks: number;
    overdue_tasks: number;
    completed_today: number;
  }[];
  status_breakdown: Record<string, number>;
}
