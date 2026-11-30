export type SupportedLanguage = "en" | "ta";

export interface SourceReference {
  source_id: string;
  source_type: string;
  source_reference: string;
  title: string;
  document_version: string | null;
  section: string | null;
  page_number: number | null;
  route_url: string | null;
}

export interface SuggestedAction {
  label: string;
  route: string;
}

export interface AssistantMessage {
  id: string;
  conversation_id: string;
  sender: "user" | "assistant" | "system";
  content: string;
  message_type: string;
  language: SupportedLanguage;
  intent: string | null;
  requires_clarification: boolean;
  requires_human_support: boolean;
  model_provider: string | null;
  model_name: string | null;
  processing_status: string;
  sources: SourceReference[];
  suggested_actions: SuggestedAction[];
  created_at: string;
}

export interface AssistantConversation {
  id: string;
  title: string;
  language: SupportedLanguage;
  status: string;
  created_at: string;
  updated_at: string;
  last_message_at: string;
}

export interface AssistantConversationDetail extends AssistantConversation {
  messages: AssistantMessage[];
}

export interface SendMessageResponse {
  user_message: AssistantMessage;
  assistant_message: AssistantMessage;
  disclaimer: string;
}

export interface AssistantCapabilities {
  enabled: boolean;
  provider: string;
  model_name: string;
  model_available: boolean;
  provider_healthy: boolean;
  streaming_enabled: boolean;
  feedback_enabled: boolean;
  supported_languages: string[];
  disclaimer: string;
  unavailable_reason: string | null;
}

export interface SuggestedPromptItem {
  label: string;
  prompt: string;
  language: SupportedLanguage;
}

export interface HandoffPreview {
  conversation_id: string;
  proposed_category: string;
  proposed_subject: string;
  proposed_summary: string;
  included_references: string[];
  notice: string;
}

export interface HandoffConfirmResponse {
  id: string;
  conversation_id: string;
  support_ticket_id: string;
  ticket_reference: string;
  ticket_status: string;
  status: string;
  created_at: string;
}
