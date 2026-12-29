import { apiRequest } from "@/services/api-client";

export interface ChatCitationDTO {
  citation_id: string;
  snapshot_id: string;
  evidence_type: string;
  relative_path: string | null;
  start_line: number | null;
  end_line: number | null;
  symbol_name: string | null;
  excerpt: string;
  validated: boolean;
  validation_note: string;
}

export interface ChatToolTraceDTO {
  tool_name: string;
  result_count: number;
  status: string;
  duration_ms: number;
  summary: string;
}

export interface ChatMessageDTO {
  id: string;
  conversation_id: string;
  snapshot_id: string;
  role: "user" | "assistant";
  content: string;
  intent: string | null;
  route: string | null;
  generation_mode: string;
  tool_traces: ChatToolTraceDTO[];
  citations: ChatCitationDTO[];
  total_tokens: number;
  created_at: string | null;
}

export interface ChatConversationDTO {
  id: string;
  project_id: string;
  snapshot_id: string;
  title: string;
  created_at: string | null;
}

export async function listConversations(projectId: string): Promise<{ conversations: ChatConversationDTO[] }> {
  return apiRequest(`/api/v1/projects/${encodeURIComponent(projectId)}/conversations`);
}

export async function createConversation(
  projectId: string,
  snapshotId: string,
  title: string
): Promise<ChatConversationDTO> {
  return apiRequest(`/api/v1/projects/${encodeURIComponent(projectId)}/conversations`, {
    method: "POST",
    body: JSON.stringify({ snapshot_id: snapshotId, title }),
  });
}

export async function listMessages(conversationId: string): Promise<{ messages: ChatMessageDTO[] }> {
  return apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`);
}

export async function sendChatMessage(
  conversationId: string,
  content: string,
  useLlm = true
): Promise<ChatMessageDTO> {
  return apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    body: JSON.stringify({ content, use_llm: useLlm }),
  });
}
