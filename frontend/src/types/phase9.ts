export interface ChannelAvailability {
  channel: "in_app" | "email" | "sms" | "whatsapp";
  configured: boolean;
  status: "available" | "unavailable";
  reason: string;
}

export interface NotificationItem {
  id: string;
  channel: string;
  event_type: string;
  title: string;
  body: string;
  action_url: string | null;
  delivery_status: string;
  read_at: string | null;
  created_at: string;
  why_received_reason: string | null;
  source_reference_type: string | null;
  source_reference_id: string | null;
}

export interface NotificationCenterPayload {
  items: NotificationItem[];
  unread_count: number;
  total_count: number;
  channel_availability: ChannelAvailability[];
}

export interface NotificationPreferencePayload {
  in_app_enabled: boolean;
  email_enabled: boolean;
  sms_enabled: boolean;
  whatsapp_enabled: boolean;
  claims_updates: boolean;
  payment_reminders: boolean;
  renewal_reminders: boolean;
  document_alerts: boolean;
  repair_roadside_alerts: boolean;
  grievance_updates: boolean;
  security_alerts: boolean;
  marketing_updates: boolean;
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
  timezone: string;
  updated_at: string;
  channel_availability: ChannelAvailability[];
}

export interface NotificationDeliveryAttempt {
  id: string;
  channel: string;
  provider_name: string;
  attempt_number: number;
  status: string;
  provider_response_code: string | null;
  error_detail: string | null;
  created_at: string;
}

export interface NotificationDetailPayload {
  notification: NotificationItem;
  why_received_reason: string;
  source_reference_type: string | null;
  source_reference_id: string | null;
  delivery_attempts: NotificationDeliveryAttempt[];
}

export interface GrievanceSummary {
  id: string;
  grievance_reference: string;
  category: string;
  subject: string;
  status: string;
  priority: string;
  escalation_level: string;
  external_insurer_status: string;
  sla_due_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GrievanceDetail extends GrievanceSummary {
  description: string;
  grievance_officer_team: string | null;
  external_insurer_status_note: string;
  external_insurer_reference: string | null;
  related_claim_id: string | null;
  related_policy_id: string | null;
  related_payment_id: string | null;
  related_ticket_id: string | null;
  acknowledged_at: string | null;
  escalated_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  resolution_summary: string | null;
  feedback_rating: number | null;
  feedback_comment: string | null;
  events: Array<{
    id: string;
    event_type: string;
    from_status: string | null;
    to_status: string | null;
    actor_type: string;
    description: string;
    created_at: string;
  }>;
  messages: Array<{
    id: string;
    sender_type: string;
    message: string;
    created_at: string;
  }>;
  attachments: Array<{
    id: string;
    document_id: string | null;
    file_name: string;
    mime_type: string;
    size_bytes: number;
    created_at: string;
  }>;
}

export interface GrievanceListPayload {
  items: GrievanceSummary[];
  total_count: number;
  regulator_guidance: Record<string, string>;
}

export interface GlossaryEntry {
  slug: string;
  term: string;
  term_ta: string;
  category: string;
  plain_english_summary: string;
  plain_tamil_summary: string;
  example: string;
  source_note: string;
}

export interface AccidentGuidanceStep {
  step_number: number;
  title: string;
  title_ta: string;
  checklist: string[];
  checklist_ta: string[];
  safety_note: string;
}

export interface PolicyComparisonResponse {
  items: Array<{
    policy_id: string;
    policy_number: string;
    insurer_name: string;
    policy_type: string;
    status: string;
    idv_paise: number;
    premium_paise: number;
    deductible_paise: number | null;
    ncb_percent: number | null;
    add_ons: string[];
    start_date: string | null;
    end_date: string | null;
    provenance_note: string;
  }>;
  disclaimer: string;
}

export interface CustomerSettingsPayload {
  preferred_language: "en" | "ta";
  text_size: "standard" | "large" | "extra_large";
  high_contrast: boolean;
  reduced_motion: boolean;
  screen_reader_hints: boolean;
  date_format: "DD/MM/YYYY" | "YYYY-MM-DD";
  currency_display: string;
  updated_at: string;
}

export interface DeletionHold {
  id: string;
  hold_type: string;
  resource_type: string;
  resource_id: string | null;
  reason: string;
  is_blocking: boolean;
}

export interface PrivacyRequestItem {
  id: string;
  request_reference: string;
  request_type: string;
  status: string;
  reason: string | null;
  hold_summary: string | null;
  holds: DeletionHold[];
  requested_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
}

export interface PrivacyOverviewPayload {
  privacy_policy_version: string;
  terms_of_service_version: string;
  data_categories_collected: Array<{
    category: string;
    purpose: string;
    retention: string;
  }>;
  consents: Array<{
    id: string;
    consent_type: string;
    consent_version: string;
    granted: boolean;
    granted_at: string;
    revoked_at: string | null;
    collection_context: string;
  }>;
  active_deletion_request: PrivacyRequestItem | null;
  recent_privacy_requests: PrivacyRequestItem[];
}
