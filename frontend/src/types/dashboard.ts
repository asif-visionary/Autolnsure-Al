export interface ProfileFieldRequirement {
  field: string;
  label: string;
  completed: boolean;
  reason: string;
}

export interface ProfileCompletionSummary {
  percentage: number;
  completed_count: number;
  total_required_count: number;
  is_complete: boolean;
  missing_fields: ProfileFieldRequirement[];
}

export interface CustomerProfileData {
  id: string;
  email: string | null;
  email_verified: boolean;
  first_name: string | null;
  last_name: string | null;
  display_name: string | null;
  date_of_birth: string | null;
  phone_e164: string | null;
  phone_verified: boolean;
  phone_verified_at: string | null;
  address_line_1: string | null;
  address_line_2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country_code: string;
  preferred_language: "en" | "ta";
  has_avatar: boolean;
  avatar_url: string | null;
  avatar_url_expires_at: string | null;
  avatar_updated_at: string | null;
  account_status: string;
  onboarding_step: number;
  onboarding_completed: boolean;
  onboarding_completed_at: string | null;
  profile_completion: ProfileCompletionSummary;
  created_at: string;
  updated_at: string;
}

export interface AvatarUploadUrlResponse {
  upload_id: string;
  upload_url: string;
  expires_at: string;
  max_size_bytes: number;
  required_headers: Record<string, string>;
}

export interface AccountOverviewSummary {
  user_id: string;
  display_name: string | null;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  email_verification_status: "verified" | "pending";
  phone_e164: string | null;
  phone_verification_status: "verified" | "pending";
  account_created_at: string;
  onboarding_completed: boolean;
  onboarding_step: number;
  has_avatar: boolean;
  avatar_url: string | null;
  avatar_url_expires_at: string | null;
  profile_completion: ProfileCompletionSummary;
}

export interface DashboardStatistics {
  active_policy_count: number;
  vehicle_count: number;
  total_claim_count: number;
  pending_claim_count: number;
  policy_link_request_count: number;
  verified_policy_link_count: number;
}

export interface ActivePolicySummaryItem {
  policy_id: string;
  masked_policy_number: string;
  provider_name: string;
  policy_type: string;
  source_type: string;
  vehicle_display: string;
  vehicle_registration_normalized: string;
  start_date: string;
  expiry_date: string | null;
  customer_visible_status: string;
  coverage_summary: Record<string, unknown> | null;
  renewal_eligibility: string;
}

export interface RenewalReminderItem {
  policy_id: string;
  masked_policy_number: string;
  provider_name: string;
  vehicle_display: string;
  expiry_date: string | null;
  days_remaining: number | null;
  reminder_category: string;
  reminder_status: string;
  action_available: boolean;
  action_route: string | null;
  unavailable_reason: string | null;
}

export interface CustomerActivityItem {
  activity_id: string;
  event_type: string;
  description: string;
  created_at: string;
  related_resource_type: string | null;
  related_resource_id: string | null;
  target_route: string | null;
}

export interface ActivityFeedPageResponse {
  items: CustomerActivityItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_returned: number;
  generated_at: string;
}

export interface NotificationPreviewItem {
  notification_id: string;
  title: string;
  description: string;
  read_status: "read" | "unread";
  read_at: string | null;
  created_at: string;
  action_url: string | null;
  event_type: string;
}

export interface NotificationsPreviewSection {
  unread_count: number;
  items: NotificationPreviewItem[];
  generated_at: string;
}

export interface QuickActionItem {
  action_id: string;
  label: string;
  description: string;
  route: string;
  available: boolean;
  disabled_reason: string | null;
  category: string;
}

export type SectionState = "ok" | "empty" | "unavailable";

export interface DashboardSummaryResponse {
  account_overview: AccountOverviewSummary;
  statistics: DashboardStatistics | null;
  active_policies: ActivePolicySummaryItem[] | null;
  renewal_reminders: RenewalReminderItem[] | null;
  recent_activities: CustomerActivityItem[] | null;
  recent_activities_next_cursor: string | null;
  recent_activities_has_more: boolean;
  notifications_preview: NotificationsPreviewSection | null;
  quick_actions: QuickActionItem[];
  section_states: Record<string, SectionState>;
  section_errors: Record<string, string>;
  generated_at: string;
}
