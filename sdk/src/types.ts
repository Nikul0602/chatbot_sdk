export interface ChatbotOptions {
  endpoint: string;
  bot_id: string;
  token: string;
  conversation_id?: string;
  token_provider?: SessionTokenProvider;
  /** Timeout for each HTTP request and each host token acquisition. */
  request_timeout_ms?: number;
  external_user_id?: string;
  initially_open?: boolean;
  welcome_message?: string;
  placeholder?: string;
  theme?: ChatbotTheme;
}

export interface SessionTokenProviderContext {
  bot_id: string;
  conversation_id?: string;
}

export type SessionTokenProvider = (
  context: SessionTokenProviderContext,
) => Promise<string>;

export interface ChatbotTheme {
  primary_color?: string;
  background_color?: string;
  text_color?: string;
  border_radius?: string;
  width?: string;
  height?: string;
  position?: "bottom_right" | "bottom_left";
}

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
}

export type ChatbotErrorCode =
  | "NETWORK_ERROR"
  | "INVALID_MESSAGE"
  | "INVALID_REQUEST"
  | "UNAUTHORIZED"
  | "TOKEN_EXPIRED"
  | "SESSION_INACTIVE"
  | "FORBIDDEN"
  | "CONVERSATION_NOT_FOUND"
  | "MESSAGE_IN_PROGRESS"
  | "IDEMPOTENCY_CONFLICT"
  | "RATE_LIMITED"
  | "AI_PROVIDER_ERROR"
  | "SERVER_ERROR";

export interface ChatbotErrorDetail {
  code: ChatbotErrorCode;
  message: string;
}

export interface ChatbotError extends Error {
  code: ChatbotErrorCode;
  status?: number;
}

export interface ChatbotEventMap {
  open: void;
  close: void;
  message: Message;
  conversation_created: { conversation_id: string };
  error: ChatbotError;
}
