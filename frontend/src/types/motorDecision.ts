export interface DecisionQueueItem {
  decision_id: string | null;
  decision_reference: string | null;
  claim_id: string;
  claim_reference: string;
  assessment_id: string;
  assessment_reference: string;
  customer_reference: string;
  policy_type: string | null;
  priority: string;
  assigned_reviewer_id: string | null;
  assessment_submitted_at: string | null;
  decision_status: string;
}

export interface DecisionDashboardMetrics {
  pending_decisions: number;
  awaiting_review: number;
  returned_for_clarification: number;
  referred_to_insurer: number;
  decisions_recorded: number;
  escalated_decisions: number;
}

export interface DecisionQueueResponse {
  metrics: DecisionDashboardMetrics;
  items: DecisionQueueItem[];
}

export interface DecisionEventItem {
  id: string;
  decision_id: string;
  claim_id: string;
  actor_user_id: string;
  actor_role: string;
  event_type: string;
  previous_status: string | null;
  new_status: string | null;
  reason: string;
  request_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface MotorClaimDecisionItem {
  id: string;
  decision_reference: string;
  claim_id: string;
  assessment_id: string;
  reviewer_user_id: string;
  reviewer_role: string;
  decision_type: string;
  decision_status: string;
  decision_summary: string;
  decision_justification: string;
  rejection_reason_category: string | null;
  policy_clause_reference: string | null;
  customer_facing_explanation: string | null;
  approved_amount_paise: number | null;
  deductible_paise: number | null;
  currency: string;
  authority_reference: string | null;
  decision_version: number;
  previous_decision_id: string | null;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
  events: DecisionEventItem[];
  approvals: {
    id: string;
    approver_user_id: string;
    approval_status: string;
    approval_reason: string;
    approved_at: string;
  }[];
  insurer_record: {
    id: string;
    insurer_reference: string;
    insurer_decision_status: string;
    insurer_response_reference: string | null;
  } | null;
}

export interface DecisionReviewWorkspaceData {
  claim_overview: Record<string, unknown>;
  assessment: Record<string, unknown> | null;
  policy_info: Record<string, unknown>;
  ml_assessment: Record<string, unknown>;
  fraud_investigation: Record<string, unknown> | null;
  reviewer_authority_limit_paise: number;
  maker_checker_threshold_paise: number;
  current_decision: MotorClaimDecisionItem | null;
  decision_history: MotorClaimDecisionItem[];
}
