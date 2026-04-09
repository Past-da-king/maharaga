// WebSocket bridge server - connects Python (Neonize) to Node.js (Qwen)

import { WebSocketServer, WebSocket } from 'ws';
import { BridgeMessage, BridgeResponse } from './types.js';

const BRIDGE_PORT = 18970;

type MessageHandler = (message: BridgeMessage) => Promise<void>;

export class BridgeServer {
  private wss: WebSocketServer;
  private handler: MessageHandler;
  private connections: Set<WebSocket> = new Set();

  constructor(handler: MessageHandler) {
    this.handler = handler;
    this.wss = new WebSocketServer({ port: BRIDGE_PORT });
    this.setupServer();
  }

  private setupServer() {
    console.log(`[Bridge] WebSocket server starting on port ${BRIDGE_PORT}`);

    this.wss.on('connection', (ws) => {
      console.log('[Bridge] Python client connected');
      this.connections.add(ws);

      ws.on('message', async (data) => {
        try {
          const message: BridgeMessage = JSON.parse(data.toString());
          console.log('[Bridge] Received:', message.type, message.chat_id);
          await this.handler(message);
        } catch (error) {
          console.error('[Bridge] Error processing message:', error);
        }
      });

      ws.on('close', () => {
        console.log('[Bridge] Python client disconnected');
        this.connections.delete(ws);
      });

      ws.on('error', (error) => {
        console.error('[Bridge] WebSocket error:', error);
      });
    });
  }

  async sendResponse(response: BridgeMessage): Promise<void> {
    const message = JSON.stringify(response);
    const promises = Array.from(this.connections).map((ws) => {
      if (ws.readyState === WebSocket.OPEN) {
        return new Promise<void>((resolve) => {
          ws.send(message, () => resolve());
        });
      }
      return Promise.resolve();
    });

    await Promise.all(promises);
  }

  close() {
    this.wss.close();
    console.log('[Bridge] Server closed');
  }
}
