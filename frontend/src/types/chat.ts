export interface ChatMessage {
  id?: string;
  role: "user" | "assistant" | "system";
  content: string;
  sources?: { path: string; score: number }[];
  formatted?: boolean;
  attachments?: { name: string; type: string }[];
  seq?: number;
  client_message_id?: string;
}

export interface ChatSession {
  id: string;
  title: string;
  last_message: string;
  created_at: string;
  message_count: number;
  is_active: boolean;
  status?: string;
  version?: number;
}

export interface RawSession {
  id: string | number;
  title?: string;
  last_message?: string;
  created_at?: string;
  message_count?: number | string;
  is_active?: boolean | number | string;
  status?: string;
  version?: number | string;
}

export interface TaskCandidate {
  title: string;
  due_ts?: number;
  confidence?: number;
}
