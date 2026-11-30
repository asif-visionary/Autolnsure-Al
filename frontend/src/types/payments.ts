export interface GatewayCapabilities {
  gateway: string;
  mode: string;
  available: boolean;
  checkout_key_id: string | null;
  upi_intent_supported: boolean;
  dynamic_qr_supported: boolean;
  cards_supported: boolean;
  netbanking_supported: boolean;
  capture_mode: string;
}

export interface PremiumObligation {
  id: string;
  policy_id: string | null;
  renewal_request_id: string | null;
  quote_id: string | null;
  obligation_type: string;
  policy_number_masked: string | null;
  insurer_name: string | null;
  vehicle_registration_masked: string | null;
  vehicle_make_model: string | null;
  policy_type: string | null;
  base_premium_paise: number;
  tax_paise: number;
  discount_paise: number;
  amount_paise: number;
  currency: string;
  status: string;
  eligibility_state: string;
  eligibility_reason: string | null;
  source_reference: string | null;
  due_at: string | null;
  paid_at: string | null;
  created_at: string;
}

export interface PaymentOrder {
  id: string;
  premium_obligation_id: string;
  gateway: string;
  gateway_order_id: string;
  receipt_ref: string;
  amount_paise: number;
  currency: string;
  order_status: string;
  checkout_key_id: string | null;
  merchant_name: string;
  upi_intent_supported: boolean;
  dynamic_qr_supported: boolean;
  cards_supported: boolean;
  netbanking_supported: boolean;
  expires_at: string;
  created_at: string;
}

export interface PaymentSummary {
  id: string;
  premium_obligation_id: string;
  payment_order_id: string;
  gateway_payment_id: string;
  policy_id: string | null;
  policy_number_masked: string | null;
  purpose: string;
  amount_paise: number;
  refunded_amount_paise: number;
  currency: string;
  payment_status: string;
  payment_method_category: string;
  merchant_settlement_status: string;
  receipt_available: boolean;
  receipt_number: string | null;
  captured_at: string | null;
  created_at: string;
}

export interface PaymentAttemptItem {
  id: string;
  attempt_number: number;
  gateway_payment_id_masked: string | null;
  payment_method_category: string;
  attempt_status: string;
  failure_category: string | null;
  created_at: string;
}

export interface PaymentAuditEventItem {
  id: string;
  event_type: string;
  actor_type: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface PaymentDetail extends PaymentSummary {
  attempts: PaymentAttemptItem[];
  audit_events: PaymentAuditEventItem[];
  refundable_balance_paise: number;
}

export interface PaymentVerifyResponse {
  payment_order_id: string;
  order_status: string;
  obligation_status: string;
  payment: PaymentSummary | null;
  message: string;
}

export interface PaymentListResponse {
  items: PaymentSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface RefundItem {
  id: string;
  payment_id: string;
  gateway_refund_id: string | null;
  requested_amount_paise: number;
  currency: string;
  refund_status: string;
  reason: string;
  safe_failure_reason: string | null;
  requested_at: string;
  processed_at: string | null;
  completed_at: string | null;
}

export interface ReceiptInfo {
  id: string;
  payment_id: string;
  receipt_number: string;
  document_type: string;
  amount_paise: number;
  currency: string;
  policy_number_masked: string | null;
  generated_at: string;
  download_url: string;
}
