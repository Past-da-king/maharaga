// WhatsApp client for bridge communication

import WebSocket from 'ws';
import { BridgeMessage } from './types.js';

const BRIDGE_URL = process.env.BRIDGE_URL || 'ws://localhost:18970';

export class WhatsAppBridgeClient {
  private ws: WebSocket | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 10;

  async connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      console.log('[WhatsAppBridge] Connecting to bridge...');
      
      this.ws = new WebSocket(BRIDGE_URL);

      this.ws.on('open', () => {
        console.log('[WhatsAppBridge] Connected to bridge');
        this.reconnectAttempts = 0;
        resolve();
      });

      this.ws.on('error', (error) => {
        console.error('[WhatsAppBridge] Connection error:', error);
        reject(error);
      });

      this.ws.on('close', () => {
        console.log('[WhatsAppBridge] Disconnected, attempting reconnect...');
        this.handleReconnect();
      });
    });
  }

  private handleReconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);
      
      console.log(`[WhatsAppBridge] Reconnect attempt ${this.reconnectAttempts} in ${delay}ms`);
      setTimeout(() => this.connect(), delay);
    } else {
      console.error('[WhatsAppBridge] Max reconnect attempts reached');
    }
  }

  async sendResponse(message: BridgeMessage): Promise<void> {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      throw new Error('WebSocket not connected');
    }

    this.ws.send(JSON.stringify(message));
  }

  disconnect() {
    if (this.ws) {
      this.ws.close();
    }
  }
}
