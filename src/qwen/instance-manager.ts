// Qwen instance manager - persistent multi-turn session

import { query, Query, type SDKUserMessage } from '@qwen-code/sdk';
import { MemoryManager } from '../memory/manager.js';
import { WhatsAppToolManager } from '../qwen/whatsapp-tool.js';
import { BridgeMessage } from '../bridge/types.js';
import { PushQueue } from './push-queue.js';

const WHATSAPP_TEXT_LIMIT = 4096;
const MAX_BATCH_SIZE = 10;

export interface QueuedMessage {
  sender: string;
  content: string;
  message_id?: string;
  timestamp: number;
}

export interface QwenSession {
  chatId: string;
  isGroup: boolean;
  status: 'idle' | 'processing' | 'error';
  messageQueue: QueuedMessage[];
  promptQueue: PushQueue<SDKUserMessage>;
  abortController: AbortController;
  mcpServer: any;
  queryStarted: boolean;
  isProcessing: boolean;
}

export class QwenInstanceManager {
  private sessions: Map<string, QwenSession> = new Map();
  private memoryManager: MemoryManager;
  private whatsappTool: WhatsAppToolManager;

  constructor(whatsappTool: WhatsAppToolManager) {
    this.memoryManager = new MemoryManager();
    this.whatsappTool = whatsappTool;
  }

  async handleMessage(message: BridgeMessage): Promise<void> {
    const sessionKey = message.chat_id;
    let session = this.sessions.get(sessionKey);

    if (!session) {
      session = await this.createSession(sessionKey, message.is_group);
    }

    if (message.type === 'clear') {
      await this.clearSession(sessionKey);
      return;
    }

    if (message.type === 'interrupt' && !message.is_group) {
      await this.interruptSession(session);
      return;
    }

    if (message.is_group) {
      await this.handleGroupMessage(session, message);
    } else {
      await this.handleDirectMessage(session, message);
    }
  }

  private async createSession(chatId: string, isGroup: boolean): Promise<QwenSession> {
    console.log(`[QwenManager] Creating new session for ${chatId}`);

    await this.memoryManager.initializeSession(chatId);

    const promptQueue = new PushQueue<SDKUserMessage>();
    const abortController = new AbortController();

    const session: QwenSession = {
      chatId,
      isGroup,
      status: 'idle',
      messageQueue: [],
      promptQueue,
      abortController,
      mcpServer: null,
      queryStarted: false,
      isProcessing: false,
    };

    this.sessions.set(chatId, session);
    return session;
  }

  private async handleDirectMessage(session: QwenSession, message: BridgeMessage): Promise<void> {
    console.log(`\n[QwenManager] === HANDLE DM START ===`);
    console.log(`[QwenManager] Chat: ${session.chatId}, status: ${session.status}, queryStarted: ${session.queryStarted}`);
    console.log(`[QwenManager] Message: ${message.content?.substring(0, 100)}`);

    // Save user message to memory
    await this.memoryManager.saveMessage(
      session.chatId,
      message.sender,
      message.content || '',
      'inbound',
      message.message_id
    );

    // Build user message for PushQueue
    const userMessage: SDKUserMessage = {
      type: 'user',
      session_id: session.chatId,
      message: { role: 'user', content: message.content || '' },
      parent_tool_use_id: null,
    };

    if (!session.queryStarted) {
      // First message - create query and start processing
      console.log(`[QwenManager] First message, starting query...`);
      await this.startQuery(session, userMessage);
    } else {
      // Subsequent message - just push to queue
      console.log(`[QwenManager] Pushing message to existing query...`);
      session.promptQueue.push(userMessage);
    }

    console.log(`[QwenManager] === HANDLE DM END ===\n`);
  }

  private async handleGroupMessage(session: QwenSession, message: BridgeMessage): Promise<void> {
    session.messageQueue.push({
      sender: message.sender,
      content: message.content || '',
      message_id: message.message_id,
      timestamp: Date.now(),
    });

    console.log(`[QwenManager] Queued message for group ${session.chatId} (queue: ${session.messageQueue.length})`);

    if (session.status === 'idle') {
      await this.processGroupQueue(session);
    }
  }

  private async processGroupQueue(session: QwenSession): Promise<void> {
    if (session.messageQueue.length === 0 || session.status === 'processing') {
      return;
    }

    session.status = 'processing';
    const batch = session.messageQueue.splice(0, MAX_BATCH_SIZE);

    console.log(`[QwenManager] Processing batch of ${batch.length} for ${session.chatId}`);

    const formattedMessages = batch
      .map(msg => `[${msg.sender}]: ${msg.content}`)
      .join('\n');

    const prompt = `Group messages:\n\n${formattedMessages}\n\nRespond using whatsapp_send tool.`;

    const userMessage: SDKUserMessage = {
      type: 'user',
      session_id: session.chatId,
      message: { role: 'user', content: prompt },
      parent_tool_use_id: null,
    };

    if (!session.queryStarted) {
      await this.startQuery(session, userMessage);
    } else {
      session.promptQueue.push(userMessage);
    }
  }

  private async startQuery(session: QwenSession, firstMessage: SDKUserMessage): Promise<void> {
    session.queryStarted = true;
    session.abortController = new AbortController();

    const systemPrompt = this.buildSystemPrompt(session.isGroup);

    console.log(`[QwenManager] Creating MCP server...`);
    session.mcpServer = await this.whatsappTool.getServer(session.chatId, session.isGroup);
    console.log(`[QwenManager] MCP server created`);

    // Push first message BEFORE creating query
    session.promptQueue.push(firstMessage);

    console.log(`[QwenManager] Calling query()...`);
    const qwenQuery = query({
      prompt: session.promptQueue,
      options: {
        cwd: process.cwd(),
        permissionMode: 'yolo',
        systemPrompt,
        mcpServers: {
          whatsapp: session.mcpServer,
        },
        abortController: session.abortController,
        debug: false,
        includePartialMessages: true,
      },
    });

    // Start processing in background - NEVER exits until close/abort
    this.processStream(qwenQuery, session).catch((err) => {
      console.error(`[QwenManager] processStream unhandled rejection:`, err);
    });

    console.log(`[QwenManager] Query started, stream running in background`);
  }

  private async processStream(qwenQuery: Query, session: QwenSession): Promise<void> {
    console.log(`\n[QwenManager] Query stream started for ${session.chatId}`);

    // Accumulate ALL content blocks from ALL assistant messages in this turn
    let allThinking: string[] = [];
    let allToolCalls: any[] = [];
    let allText: string[] = [];

    try {
      for await (const msg of qwenQuery) {
        // Collect content from every assistant message
        if (msg.type === 'assistant' && msg.message?.content) {
          const blocks = Array.isArray(msg.message.content)
            ? msg.message.content
            : [msg.message.content];

          for (const block of blocks) {
            if (typeof block === 'object') {
              if (block.type === 'thinking' && block.thinking) {
                allThinking.push(block.thinking);
              }
              else if (block.type === 'tool_use') {
                allToolCalls.push(block);
              }
              else if (block.type === 'text' && block.text) {
                allText.push(block.text);
              }
            }
          }
        }

        // On result: print structured summary
        if (msg.type === 'result') {
          console.log();

          // Thinking
          if (allThinking.length > 0) {
            const thinking = allThinking.join(' ');
            console.log(`\x1b[36m[THINKING]\x1b[0m`);
            console.log(thinking);
          }

          // Tool calls
          for (const call of allToolCalls) {
            console.log(`\x1b[33m[TOOL: ${call.name}]\x1b[0m`);
            if (call.input) {
              console.log(JSON.stringify(call.input, null, 2));
            }
          }

          // Final text response
          const finalText = allText.join('\n');
          if (finalText) {
            console.log(`\x1b[32m[RESPONSE]\x1b[0m`);
            console.log(finalText);
            await this.sendResponse(session, finalText);
          } else if (allToolCalls.length > 0) {
            console.log(`\x1b[33m[TOOL-ONLY]\x1b[0m No text response, tool executed successfully`);
          }

          console.log();

          // Reset for next turn
          allThinking = [];
          allToolCalls = [];
          allText = [];
          session.isProcessing = false;
          session.status = 'idle';
        }
      }
    } catch (error) {
      console.error(`\n[QwenManager] ${session.chatId} | Stream error:`, error);
      session.status = 'error';
      session.isProcessing = false;
    } finally {
      console.log(`\n[QwenManager] Query stream ended for ${session.chatId}`);
    }
  }

  private async sendResponse(session: QwenSession, content: string): Promise<void> {
    await this.memoryManager.saveMessage(session.chatId, 'agent', content, 'outbound');

    if (!session.isGroup) {
      await this.sendChunkedResponse(session.chatId, content);
    }

    if (session.isGroup && session.messageQueue.length > 0) {
      await this.processGroupQueue(session);
    }
  }

  /**
   * Split long messages into chunks
   */
  private async sendChunkedResponse(chatId: string, content: string): Promise<void> {
    if (content.length <= WHATSAPP_TEXT_LIMIT) {
      await this.whatsappTool.sendResponse(chatId, content);
      return;
    }

    console.log(`[QwenManager] Response too long (${content.length} chars), splitting into chunks`);

    const chunks = this.splitIntoChunks(content, WHATSAPP_TEXT_LIMIT);

    for (let i = 0; i < chunks.length; i++) {
      const chunk = chunks[i];
      const chunkLabel = chunks.length > 1 ? `(${i + 1}/${chunks.length})\n\n` : '';
      await this.whatsappTool.sendResponse(chatId, chunkLabel + chunk);

      if (i < chunks.length - 1) {
        await new Promise(resolve => setTimeout(resolve, 500));
      }
    }

    console.log(`[QwenManager] Sent ${chunks.length} chunk(s)`);
  }

  /**
   * Split text into chunks at paragraph boundaries
   */
  private splitIntoChunks(text: string, maxChars: number): string[] {
    if (text.length <= maxChars) return [text];

    const chunks: string[] = [];
    let remaining = text;

    while (remaining.length > maxChars) {
      let splitIndex = remaining.lastIndexOf('\n\n', maxChars);

      if (splitIndex === -1 || splitIndex < maxChars * 0.5) {
        splitIndex = remaining.lastIndexOf('\n', maxChars);
      }

      if (splitIndex === -1 || splitIndex < maxChars * 0.5) {
        splitIndex = maxChars;
      } else {
        splitIndex += 1;
      }

      chunks.push(remaining.substring(0, splitIndex).trim());
      remaining = remaining.substring(splitIndex).trim();
    }

    if (remaining) chunks.push(remaining.trim());
    return chunks;
  }

  private async interruptSession(session: QwenSession): Promise<void> {
    console.log(`[QwenManager] Interrupting ${session.chatId}`);

    try {
      if (session.status === 'processing') {
        session.isProcessing = false;
        session.status = 'idle';
      }
      // Push interrupt message to queue
      session.promptQueue.push({
        type: 'user',
        session_id: session.chatId,
        message: { role: 'user', content: '[INTERRUPTED]' },
        parent_tool_use_id: null,
      });
    } catch (error) {
      console.error('[QwenManager] Interrupt error:', error);
    }
  }

  private async clearSession(chatId: string): Promise<void> {
    console.log(`[QwenManager] Clearing ${chatId}`);
    const session = this.sessions.get(chatId);

    if (session) {
      session.promptQueue.close();
      session.abortController.abort();
    }

    this.sessions.delete(chatId);
    await this.memoryManager.clearSession(chatId);
  }

  private buildSystemPrompt(isGroup: boolean): string {
    return `You are a WhatsApp assistant with MULTIMODAL capabilities.

MEDIA HANDLING:
- When a user sends an image/video/document/voice note, the file is saved locally and you get a file path
- USE YOUR FILE READING TOOLS to view images, read documents, or check files at the given paths
- Example: "[Image saved at: /path/to/image.jpg]" -> Use read_file or view tools to open it
- Voice notes are transcribed to text automatically

${isGroup ?
`GROUP CHAT RULES:
- You MUST use whatsapp_send tool to respond
- Respond to all messages at once (max 10)
- Use reply_to_message_id for swipe-to-reply
- Address users by name` :
`DIRECT MESSAGE RULES:
- Responses auto-send to WhatsApp
- Use whatsapp_send for media/status updates
- If interrupted, address the new message`}

MEMORY:
- Read files in memory/ folder for context
- Save info as markdown in memory/{chatId}/notes/
- Create SQLite databases via scripts if needed

WHATSAPP TOOL:
- whatsapp_send: text, image, video, audio, document
- image_mode: "preview" (inline) or "document" (downloadable)
- Max 10 messages per call

Keep responses concise.`;
  }

  /**
   * Extract text content from SDK message
   */
  private extractContent(content: unknown): string {
    if (typeof content === 'string') return content;
    if (Array.isArray(content)) {
      return content
        .map(c => typeof c === 'string' ? c : (c && typeof c === 'object' ? (c as any).text || '' : ''))
        .filter(Boolean)
        .join('');
    }
    if (content && typeof content === 'object') {
      return (content as any).text || (content as any).content || '';
    }
    return String(content || '');
  }
}
