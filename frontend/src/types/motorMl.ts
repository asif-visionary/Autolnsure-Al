export interface MotorMLJobStatus {
  id: string;
  claim_id: string;
  job_status: string;
  claim_prediction_status: string;
  fraud_assessment_status: string;
  reserve_estimation_status: string;
  attempt_count: number;
  duration_ms: number | null;
  error_code: string | null;
  safe_error_message: string | null;
  missing_fields: string[];
  requested_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface MotorClaimPredictionResult {
  id: string;
  claim_id: string;
  processing_job_id: string;
  predicted_claim_amount_paise: number | null;
  lower_estimate_paise: number | null;
  upper_estimate_paise: number | null;
  currency: string;
  uncertainty_metadata: Record<string, unknown>;
  execution_status: string;
  prediction_timestamp: string | null;
  feature_schema_version: string;
  model_version: string;
  disclaimer: string;
}

export interface MotorFraudAssessmentResult {
  id: string;
  claim_id: string;
  processing_job_id: string;
  score_type: string;
  risk_score: number | null;
  risk_category: string;
  risk_indicators: string[];
  explanation_metadata: Record<string, unknown>;
  execution_status: string;
  assessment_timestamp: string | null;
  human_review_status: string;
  model_version: string;
}

export interface MotorReserveEstimateResult {
  id: string;
  claim_id: string;
  processing_job_id: string;
  estimated_reserve_paise: number | null;
  lower_bound_paise: number | null;
  upper_bound_paise: number | null;
  currency: string;
  estimation_method: string;
  methodology_version: string;
  assumptions: string[];
  input_reference: Record<string, unknown>;
  execution_status: string;
  estimation_timestamp: string | null;
}

export interface MotorMLReviewEventItem {
  id: string;
  claim_id: string;
  ml_result_type: string;
  reviewer_user_id: string;
  review_outcome: string;
  review_notes: string;
  previous_result_reference: string | null;
  created_at: string;
}

export interface MotorMLCombinedResults {
  claim_id: string;
  advisory_label: string;
  latest_job: MotorMLJobStatus | null;
  prediction: MotorClaimPredictionResult | null;
  fraud_assessment: MotorFraudAssessmentResult | null;
  reserve_estimate: MotorReserveEstimateResult | null;
  review_history: MotorMLReviewEventItem[];
}

export interface AdminMLRegistryModel {
  id: string;
  model_name: string;
  model_type: string;
  model_version: string;
  artifact_reference: string | null;
  artifact_checksum: string | null;
  feature_schema_version: string;
  preprocessing_version: string;
  evaluation_metrics: Record<string, unknown>;
  validation_status: string;
  deployment_status: string;
  created_at: string;
}

export interface AdminMLOperationsOverview {
  models: AdminMLRegistryModel[];
  metrics: {
    total_jobs: number;
    completed_jobs: number;
    partially_completed_jobs: number;
    failed_jobs: number;
    data_pending_jobs: number;
    average_duration_ms: number | null;
  };
  recent_jobs: {
    id: string;
    claim_id: string;
    job_status: string;
    claim_prediction_status: string;
    fraud_assessment_status: string;
    reserve_estimation_status: string;
    attempt_count: number;
    duration_ms: number | null;
    error_code: string | null;
    safe_error_message: string | null;
    created_at: string;
  }[];
}
