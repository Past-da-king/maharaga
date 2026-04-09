// Bridge types for communication between Python and Node.js

export interface BridgeMessage {
  type: 'message' | 'interrupt' | 'response' | 'status' | 'clear';
  chat_id: string;
  sender: string;
  is_group: boolean;
  content?: string;
  message_id?: string;
  timestamp?: number;
}

export interface BridgeResponse {
  success: boolean;
  message?: string;
}

export interface SessionInfo {
  chat_id: string;
  is_group: boolean;
  status: 'active' | 'processing' | 'idle' | 'error';
}
