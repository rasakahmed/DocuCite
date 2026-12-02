export type DocumentStatus = "queued" | "processing" | "ready" | "failed";
export type RetrievalMode = "hybrid" | "vector" | "keyword";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserProfile;
}

export interface ProcessingJob {
  id: string;
  status: string;
  stage: string | null;
  attempt_number: number;
  chunks_created: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count: number | null;
  status: DocumentStatus;
  error_message: string | null;
  embedding_model: string | null;
  chunk_size: number | null;
  chunk_overlap: number | null;
  chunk_count: number;
  ingested_at: string | null;
  created_at: string;
  updated_at: string;
  latest_job: ProcessingJob | null;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
}

export interface DocumentUploadResponse {
  uploaded: DocumentItem[];
}

export interface CollectionSummary {
  id: string;
  name: string;
  description: string | null;
  document_count: number;
  ready_document_count: number;
  created_at: string;
  updated_at: string;
}

export interface CollectionDetail extends CollectionSummary {
  documents: DocumentItem[];
}

export interface CollectionListResponse {
  items: CollectionSummary[];
  total: number;
}

export interface CitationItem {
  id: string;
  citation_index: number;
  document_id: string;
  chunk_id: string;
  document_name: string;
  page_number: number;
  supporting_quote: string;
  char_start: number | null;
  char_end: number | null;
  verification_status: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  rewritten_query: string | null;
  retrieval_mode: string | null;
  is_refusal: boolean;
  latency_ms: number | null;
  citations: CitationItem[];
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  collection_id: string | null;
  document_id: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: MessageItem[];
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
}

export interface ChatTurnResponse {
  conversation_id: string;
  user_message: MessageItem;
  assistant_message: MessageItem;
  retrieval_latency_ms: number;
  generation_latency_ms: number;
  total_latency_ms: number;
}

export interface DashboardCounts {
  documents_total: number;
  documents_ready: number;
  documents_in_progress: number;
  documents_failed: number;
  chunks_total: number;
  collections_total: number;
  conversations_total: number;
}

export interface DashboardSummary {
  counts: DashboardCounts;
  recent_documents: DocumentItem[];
  recent_conversations: ConversationSummary[];
  active_documents: DocumentItem[];
}
