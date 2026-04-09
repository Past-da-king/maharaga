// WhatsApp MCP tool for Qwen

import { z } from 'zod';
import { tool, createSdkMcpServer, type McpSdkServerConfigWithInstance } from '@qwen-code/sdk';
import WebSocket from 'ws';
import { BridgeMessage } from '../bridge/types.js';

const BRIDGE_RESPONSE_PORT = 18971;
const BRIDGE_RESPONSE_HOST = '127.0.0.1';

export class WhatsAppToolManager {
  private wsConnection: WebSocket | null = null;

  private async getWsConnection(): Promise<WebSocket> {
    if (this.wsConnection && this.wsConnection.readyState === WebSocket.OPEN) {
      return this.wsConnection;
    }

    return new Promise((resolve, reject) => {
      const ws = new WebSocket(`ws://${BRIDGE_RESPONSE_HOST}:${BRIDGE_RESPONSE_PORT}`);
      
      ws.on('open', () => {
        this.wsConnection = ws;
        resolve(ws);
      });
      
      ws.on('error', (error) => {
        console.error('[WhatsAppTool] WebSocket connection error:', error);
        reject(error);
      });
    });
  }

  async getServer(chatId: string, isGroup: boolean): Promise<McpSdkServerConfigWithInstance> {
    const whatsappSendTool = tool(
      'whatsapp_send',
      isGroup 
        ? 'Send WhatsApp messages to group members. REQUIRED for group chats. Send up to 10 messages at once.'
        : 'Send WhatsApp messages, media, or status updates. Optional for DMs (responses auto-send).',
      {
        messages: z.array(z.object({
          to: z.string().describe('WhatsApp JID (phone number or group ID)'),
          text: z.string().describe('Message text content'),
          reply_to_message_id: z.string().optional().describe('Message ID to reply to (swipe-to-reply)'),
          type: z.enum(['text', 'image', 'video', 'audio', 'document']).default('text').describe('Message type'),
          file_path: z.string().optional().describe('Path to media file (for non-text messages)'),
          caption: z.string().optional().describe('Caption for media messages'),
          image_mode: z.enum(['preview', 'document']).optional().describe('For images: "preview" shows inline, "document" sends as downloadable file')
        })).max(10).describe('Array of messages to send (max 10)')
      },
      async (args) => {
        try {
          console.log(`\n${'─'.repeat(60)}`);
          console.log(`[WhatsAppTool] Sending ${args.messages.length} message(s)`);
          console.log(`${'─'.repeat(60)}`);

          for (let i = 0; i < args.messages.length; i++) {
            const msg = args.messages[i];
            
            console.log(`\n  Message ${i + 1}/${args.messages.length}:`);
            console.log(`    To: ${msg.to}`);
            console.log(`    Type: ${msg.type}`);
            if (msg.reply_to_message_id) {
              console.log(`    Reply to: ${msg.reply_to_message_id}`);
            }
            if (msg.caption) {
              console.log(`    Caption: ${msg.caption}`);
            }
            
            console.log(`    Text (${msg.text.length} chars):`);
            console.log(`    ${'─'.repeat(50)}`);
            console.log(msg.text);
            console.log(`    ${'─'.repeat(50)}`);

            const bridgeMessage: BridgeMessage = {
              type: 'response',
              chat_id: chatId,
              sender: 'agent',
              is_group: isGroup,
              content: JSON.stringify(msg),
              timestamp: Date.now(),
            };

            await this.sendToBridge(bridgeMessage);
            console.log(`  Sent message ${i + 1}/${args.messages.length}`);
          }

          console.log(`\n[WhatsAppTool] All ${args.messages.length} message(s) sent successfully\n`);

          return {
            content: [{ type: 'text', text: `Successfully sent ${args.messages.length} message(s)` }]
          };
        } catch (error) {
          console.error(`\n[WhatsAppTool] Error sending messages:`, error);
          return {
            content: [{ type: 'text', text: `Error: ${error instanceof Error ? error.message : 'Unknown error'}` }],
            isError: true
          };
        }
      }
    );

    return createSdkMcpServer({
      name: 'whatsapp',
      tools: [whatsappSendTool],
    });
  }

  private async sendToBridge(message: BridgeMessage): Promise<void> {
    const ws = await this.getWsConnection();
    
    return new Promise((resolve, reject) => {
      ws.send(JSON.stringify(message), (error) => {
        if (error) {
          reject(error);
        } else {
          resolve();
        }
      });
    });
  }

  async sendResponse(chatId: string, text: string): Promise<void> {
    console.log(`[WhatsAppTool] Auto-sending response to ${chatId}`);
    
    const bridgeMessage: BridgeMessage = {
      type: 'response',
      chat_id: chatId,
      sender: 'agent',
      is_group: false,
      content: JSON.stringify({
        to: chatId,
        text: text,
        type: 'text'
      }),
      timestamp: Date.now(),
    };

    await this.sendToBridge(bridgeMessage);
    console.log(`[WhatsAppTool] Response sent successfully`);
  }
}
