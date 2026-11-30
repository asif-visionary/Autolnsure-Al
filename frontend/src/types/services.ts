export interface GarageServiceItem {
  id: string;
  service_type: string;
  vehicle_categories: string[];
  availability_status: string;
  source: string;
  verified_at: string | null;
}

export interface InsurerNetworkStatus {
  id: string;
  insurer_code: string;
  insurer_name: string;
  network_status: string;
  cashless_verified_now: boolean;
  eligible_product_types: string[];
  vehicle_categories: string[];
  effective_from: string;
  effective_to: string | null;
  verification_source: string;
  last_verified_at: string;
}

export interface GarageSummary {
  id: string;
  name: string;
  address: string;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  latitude: number | null;
  longitude: number | null;
  distance_km: number | null;
  verified_phone: string | null;
  opening_hours_text: string | null;
  website: string | null;
  garage_status: string;
  verification_status: string;
  data_source: string;
  last_verified_at: string | null;
  services: GarageServiceItem[];
  network_affiliations: InsurerNetworkStatus[];
  cashless_eligible_for_query: boolean;
}

export interface GarageSearchResponse {
  directory_available: boolean;
  map_available: boolean;
  map_provider: string;
  map_tile_url_template: string | null;
  map_attribution: string | null;
  geocoding_available: boolean;
  items: GarageSummary[];
  total: number;
  message: string | null;
}

export interface RepairEventItem {
  id: string;
  repair_job_id: string;
  event_type: string;
  description: string;
  source: string;
  actor_type: string;
  actor_reference: string | null;
  attachment_document_id: string | null;
  created_at: string;
}

export interface RepairEstimateItem {
  id: string;
  repair_job_id: string;
  estimate_reference: string;
  estimate_version: number;
  submitted_by: string;
  parts_paise: number;
  labour_paise: number;
  tax_paise: number;
  discount_paise: number;
  estimate_amount_paise: number;
  currency: string;
  line_items: Array<Record<string, unknown>>;
  estimate_status: string;
  document_reference: string | null;
  submitted_at: string;
}

export interface RepairApprovalItem {
  id: string;
  repair_job_id: string;
  estimate_id: string | null;
  approval_status: string;
  approved_scope: string | null;
  approved_amount_paise: number;
  currency: string;
  conditions_customer: string | null;
  authorization_source: string;
  reference_document: string | null;
  approved_at: string;
}

export interface VehicleDeliveryItem {
  id: string;
  repair_job_id: string;
  delivery_status: string;
  quality_check_status: string;
  pickup_location: string | null;
  handover_notes: string | null;
  final_invoice_reference: string | null;
  scheduled_at: string | null;
  delivered_at: string | null;
  acknowledgement_reference: string | null;
  updated_at: string;
}

export interface RepairJobSummary {
  id: string;
  repair_reference: string;
  claim_id: string;
  claim_number: string | null;
  vehicle_id: string;
  vehicle_label: string | null;
  policy_id: string;
  garage: GarageSummary | null;
  repair_status: string;
  delay_reason_customer: string | null;
  outstanding_info_note: string | null;
  start_date: string | null;
  estimated_completion_date: string | null;
  estimated_completion_source: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface RepairJobDetail extends RepairJobSummary {
  timeline: RepairEventItem[];
  estimates: RepairEstimateItem[];
  approvals: RepairApprovalItem[];
  delivery: VehicleDeliveryItem | null;
}

export interface SurveyorAssignment {
  id: string;
  claim_id: string;
  surveyor_display_name: string;
  surveyor_reference: string;
  organization_reference: string | null;
  assignment_status: string;
  contact_instructions: string | null;
  created_at: string;
}

export interface SurveyorAppointment {
  id: string;
  assignment_id: string | null;
  claim_id: string;
  scheduled_at: string;
  timezone: string;
  location: string;
  appointment_status: string;
  preparation_checklist: string[];
  reschedule_reference: string | null;
  notes_customer: string | null;
  created_at: string;
  updated_at: string;
}

export interface RoadsideServiceCatalogItem {
  service_type: string;
  display_name: string;
  description: string;
  live_dispatch_available: boolean;
}

export interface RoadsideServicesResponse {
  provider_mode: string;
  live_dispatch_available: boolean;
  services: RoadsideServiceCatalogItem[];
  notice: string;
}

export interface RoadsideProviderAssignment {
  id: string;
  provider_name: string;
  assigned_resource_reference: string | null;
  assignment_status: string;
  estimated_arrival_at: string | null;
  accepted_at: string | null;
  updated_at: string;
}

export interface RoadsideRequestItem {
  id: string;
  public_request_reference: string;
  vehicle_id: string;
  policy_id: string | null;
  assistance_type: string;
  request_status: string;
  coverage_eligibility_status: string;
  eligibility_explanation: string | null;
  location_address: string;
  latitude_approx: number | null;
  longitude_approx: number | null;
  contact_phone_masked: string | null;
  issue_description: string;
  vehicle_condition: string | null;
  obstructing_traffic: boolean;
  provider_reference: string | null;
  assignment: RoadsideProviderAssignment | null;
  submitted_at: string;
  accepted_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface RoadsideServiceEvent {
  id: string;
  event_type: string;
  description: string;
  source: string;
  created_at: string;
}

export interface EmergencyContactItem {
  category: string;
  label: string;
  phone: string;
  jurisdiction: string;
  source: string;
  last_verified_at: string;
  notes: string | null;
}

export interface EmergencyContactsResponse {
  disclaimer: string;
  contacts: EmergencyContactItem[];
}

export interface SupportMessageItem {
  id: string;
  ticket_id: string;
  sender_type: string;
  sender_reference: string;
  message: string;
  created_at: string;
}

export interface SupportAttachmentItem {
  id: string;
  ticket_id: string;
  message_id: string | null;
  document_id: string;
  created_at: string;
}

export interface SupportTicketSummary {
  id: string;
  ticket_reference: string;
  category: string;
  subject: string;
  status: string;
  priority: string;
  assigned_team: string | null;
  preferred_contact_method: string;
  related_claim_id: string | null;
  related_policy_id: string | null;
  related_vehicle_id: string | null;
  related_payment_id: string | null;
  resolution_summary: string | null;
  feedback_rating: number | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface SupportTicketDetail extends SupportTicketSummary {
  description: string;
  feedback_comment: string | null;
  messages: SupportMessageItem[];
  attachments: SupportAttachmentItem[];
}
