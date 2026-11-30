export type VehicleCategory = "two_wheeler" | "private_car" | "commercial_ltv" | "commercial_htv";
export type FuelType = "petrol" | "diesel" | "cng" | "ev" | "hybrid";

export interface VehicleItem {
  id: string;
  registration_number: string;
  display_registration_number: string;
  registration_state: string | null;
  make: string;
  model: string;
  variant: string | null;
  manufacturing_year: number;
  fuel_type: FuelType;
  vehicle_category: VehicleCategory;
  body_type: string | null;
  engine_cc: number | null;
  transmission: string | null;
  odometer_km: number | null;
  usage_type: "private" | "commercial";
  purchase_date: string | null;
  estimated_value_paise: number | null;
  vin_masked: string | null;
  has_chassis_ref: boolean;
  has_engine_ref: boolean;
  vehicle_description: string | null;
  vehicle_status: string;
  verification_status: string;
  verification_source: string | null;
  ownership_declaration: string;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface VehicleListResponse {
  items: VehicleItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface VehicleDocumentItem {
  id: string;
  vehicle_id: string;
  document_type: string;
  original_filename: string;
  content_type: string;
  file_size: number;
  processing_status: string;
  verification_status: string;
  ocr_observed_fields: Record<string, unknown> | null;
  ocr_confidence: number | null;
  retention_locked: boolean;
  uploaded_at: string | null;
  verified_at: string | null;
  created_at: string;
}

export interface VehicleVerificationRecord {
  id: string;
  vehicle_id: string;
  verification_source: string;
  provider_reference: string | null;
  verification_status: string;
  failure_category: string | null;
  message: string | null;
  requested_at: string;
  completed_at: string | null;
}

export interface VehiclePolicyLinkSummary {
  policy_id: string;
  masked_policy_number: string;
  insurer_name: string;
  policy_type: string;
  status: string;
  verification_status: string;
  source_type: string;
  effective_from: string;
  effective_to: string | null;
}

export interface VehicleDetailResponse {
  vehicle: VehicleItem;
  documents: VehicleDocumentItem[];
  policies: VehiclePolicyLinkSummary[];
  verifications: VehicleVerificationRecord[];
}

export interface PolicySummaryItem {
  id: string;
  vehicle_id: string;
  vehicle_display: string;
  vehicle_registration_normalized: string;
  masked_policy_number: string;
  insurer_name: string;
  insurer_code: string;
  policy_type: string;
  product_name: string | null;
  status: string;
  insurer_raw_status: string | null;
  verification_status: string;
  information_source: string;
  source_type: string;
  idv_paise: number;
  premium_amount_paise: number;
  tax_paise: number;
  total_premium_paise: number;
  compulsory_deductible_paise: number;
  voluntary_deductible_paise: number;
  ncb_percentage: number | null;
  currency: string;
  issue_date: string | null;
  effective_from: string;
  effective_to: string | null;
  verified_at: string | null;
  renewal_status: string | null;
  created_at: string;
}

export interface PolicyListResponse {
  items: PolicySummaryItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PolicyCoverageItem {
  id: string;
  coverage_code: string;
  coverage_name: string;
  availability_state: "covered" | "not_covered" | "unavailable" | "unknown" | "not_applicable";
  sum_insured_paise: number | null;
  deductible_paise: number | null;
  clause_reference: string | null;
  description: string | null;
  source: string;
}

export interface PolicyAddonItem {
  id: string;
  addon_type: string;
  description: string;
  limit_paise: number | null;
  terms_reference: string | null;
  source: string;
  verification_status: string;
}

export interface PolicyExclusionItem {
  id: string;
  exclusion_category: string;
  description: string;
  source_document_reference: string | null;
  verification_status: string;
}

export interface PolicyDocumentItem {
  id: string;
  policy_id: string;
  document_type: string;
  version: number;
  original_filename: string;
  content_type: string;
  file_size: number;
  source: string;
  is_official_contract: boolean;
  verification_status: string;
  issued_at: string | null;
  created_at: string;
}

export interface PolicyDetailResponse {
  policy: PolicySummaryItem;
  insurer_contact: Record<string, unknown> | null;
  coverages: PolicyCoverageItem[];
  addons: PolicyAddonItem[];
  exclusions: PolicyExclusionItem[];
  documents: PolicyDocumentItem[];
}

export interface RenewalRequestItem {
  id: string;
  policy_id: string;
  request_status: string;
  provider_reference: string | null;
  quote_reference: string | null;
  failure_reason: string | null;
  requested_at: string;
  updated_at: string;
  message?: string | null;
}

export interface PolicyChangeRequestItem {
  id: string;
  policy_id: string;
  change_type: string;
  proposed_data_json: Record<string, unknown>;
  request_status: string;
  provider_reference: string | null;
  notes: string | null;
  requested_at: string;
  updated_at: string;
}

export interface PolicyCancellationRequestItem {
  id: string;
  policy_id: string;
  cancellation_reason: string;
  request_status: string;
  provider_reference: string | null;
  refund_amount_paise: number | null;
  refund_status: string;
  requested_at: string;
  updated_at: string;
}

export interface QuoteItem {
  id: string;
  vehicle_id: string;
  provider_code: string;
  insurer_name: string;
  product_type: string;
  product_name: string;
  quote_status: string;
  source_type: string;
  base_premium_paise: number;
  tax_paise: number;
  total_premium_paise: number;
  currency: string;
  idv_paise: number;
  compulsory_deductible_paise: number;
  voluntary_deductible_paise: number;
  coverage_snapshot_json: Record<string, string>;
  addons_snapshot_json: Array<Record<string, unknown>>;
  exclusions_snapshot_json: string[];
  provider_quote_reference: string | null;
  expires_at: string;
  created_at: string;
}

export interface QuoteListResponse {
  items: QuoteItem[];
  provider_available: boolean;
  provider_status_message: string;
  total_items: number;
}

export interface QuoteCompareResponse {
  items: Array<{
    quote: QuoteItem;
    is_expired: boolean;
    missing_fields: string[];
  }>;
  compatible_products: boolean;
  compatibility_warning: string | null;
  neutral_note: string;
}
