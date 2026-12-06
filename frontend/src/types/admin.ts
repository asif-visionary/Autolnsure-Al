export interface AdminDashboardData {
  kpis: {
    total_customers: number;
    active_staff: number;
    active_policies: number;
    applications_under_review: number;
    pending_claims: number;
    escalated_claims: number;
    documents_awaiting_verification: number;
    failed_payments: number;
    active_ai_services: number;
  };
  breakdowns: {
    policies_by_category: Record<string, number>;
    claims_by_category: Record<string, number>;
    applications_by_status: Record<string, number>;
    staff_by_role: Record<string, number>;
    payments_by_status: Record<string, number>;
  };
  recent_audit_events: {
    id: string;
    actor_role: string;
    action: string;
    resource_type: string;
    created_at: string;
  }[];
  active_announcements: AdminAnnouncementItem[];
}

export interface AdminCustomerItem {
  id: string;
  display_name: string | null;
  city: string | null;
  state: string | null;
  preferred_language: string;
  account_status: string;
  mfa_enrolled: boolean;
  onboarding_completed: boolean;
  policies_count: number;
  claims_count: number;
  created_at: string;
}

export interface DepartmentItem {
  id: string;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
  created_at: string;
}

export interface DesignationItem {
  id: string;
  code: string;
  title: string;
  level: number;
}

export interface RoleMatrixItem {
  role_code: string;
  role_name: string;
  requires_mfa: boolean;
  permissions: string[];
  assigned_users_count: number;
}

export interface AdminProductItem {
  id: string;
  insurance_type: "motor" | "health" | "life";
  code: string;
  name: string;
  insurer_name: string;
  category: string;
  status: string;
  source_reference: string;
  last_verified_date: string;
  is_active: boolean;
}

export interface AIAgentConfigItem {
  id: string;
  agent_code: string;
  name: string;
  domain: string;
  model_name: string;
  prompt_version: string;
  allowed_tools: string[];
  is_active: boolean;
  requires_human_approval: boolean;
}

export interface AIOperationsStatus {
  provider: string;
  ollama_base_url: string;
  available_models: string[];
  agents: AIAgentConfigItem[];
  total_copilot_runs: number;
  avg_latency_ms: number;
  pending_human_approvals: number;
}

export interface AdminAnnouncementItem {
  id: string;
  title: string;
  body: string;
  audience: string;
  severity: string;
  is_active: boolean;
  created_at: string;
}

export interface FeatureFlagItem {
  id: string;
  flag_key: string;
  name: string;
  description: string;
  enabled: boolean;
  environment: string;
  updated_at: string;
}

export interface ConfigVersionItem {
  id: string;
  config_key: string;
  category: string;
  version: number;
  value_json: Record<string, unknown>;
  description: string;
  is_active: boolean;
  requires_super_admin: boolean;
  created_at: string;
}

export interface ApprovalRequestItem {
  id: string;
  request_type: string;
  resource_type: string;
  resource_id: string;
  summary: string;
  status: string;
  requested_by: string;
  reviewed_by: string | null;
  review_note: string | null;
  created_at: string;
}

export interface SuperAdminDashboardData {
  total_customers: number;
  total_employees: number;
  admin_accounts: number;
  super_admin_accounts: number;
  active_insurance_products: number;
  active_policies: number;
  pending_approvals: number;
  security_alerts_count: number;
  system_health: {
    api: string;
    database: string;
    ai_provider: string;
    storage_backend: string;
    payment_gateway_mode: string;
    app_env: string;
  };
}
