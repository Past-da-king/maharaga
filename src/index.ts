// Main entry point - starts the bridge and Qwen manager

import { BridgeServer } from './bridge/server.js';
import { QwenInstanceManager } from './qwen/instance-manager.js';
import { WhatsAppToolManager } from './qwen/whatsapp-tool.js';
import { BridgeMessage } from './bridge/types.js';

async function main() {
  console.log('Maharaga - WhatsApp + Qwen Bridge System');
  console.log('==========================================\n');

  const whatsappTool = new WhatsAppToolManager();
  const qwenManager = new QwenInstanceManager(whatsappTool);

  const bridgeServer = new BridgeServer(
    async (message: BridgeMessage) => {
      await qwenManager.handleMessage(message);
    }
  );

  console.log('\nSystem ready. Waiting for WhatsApp messages...\n');

  // Handle graceful shutdown
  process.on('SIGINT', () => {
    console.log('\n\nShutting down...');
    bridgeServer.close();
    process.exit(0);
  });

  process.on('SIGTERM', () => {
    console.log('\n\nShutting down...');
    bridgeServer.close();
    process.exit(0);
  });
}

main().catch((error) => {
  console.error('Fatal error:', error);
  process.exit(1);
});
