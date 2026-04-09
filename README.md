# Maharaga - WhatsApp + Qwen Bridge System

A powerful integration between WhatsApp (via Neonize) and Qwen Code AI, enabling intelligent WhatsApp conversations with persistent AI instances.

## Architecture

```
WhatsApp Users ←→ Neonize (Python) ←→ WebSocket Bridge ←→ Qwen Instances (Node.js)
```

### Key Features

- **One Qwen instance per user/group** - Persistent conversations
- **DM interrupt** - Users can interrupt ongoing tasks (like Ctrl+C)
- **Group message batching** - Processes up to 10 messages at once
- **Auto-save memory** - All conversations saved as Markdown + SQLite
- **Media support** - Send images, videos, documents, audio
- **Reply threading** - Swipe-to-reply on WhatsApp messages
- **CLI visibility** - See all interactions on terminal, WhatsApp gets clean messages only

## Quick Start

### Prerequisites

- Node.js >= 20.0
- Python >= 3.8
- WhatsApp account for Neonize

### Installation

```bash
# Install Node.js dependencies
npm install

# Install Python dependencies
pip install -r requirements.txt
```

### Running

```bash
# Start everything (both Python and Node.js)
npm run dev

# Or run separately for development:
npm run qwen      # Just Qwen Manager
npm run neonize   # Just Neonize Bot
```

## Project Structure

```
maharaga/
├── src/
│   ├── bridge/              # WebSocket bridge system
│   │   ├── server.ts        # Node.js WebSocket server
│   │   ├── client.ts        # Node.js WebSocket client
│   │   └── types.ts         # Shared types
│   ├── qwen/                # Qwen instance management
│   │   ├── instance-manager.ts  # Creates/manages Qwen sessions
│   │   └── whatsapp-tool.ts     # WhatsApp MCP tool
│   ├── memory/              # Memory system
│   │   └── manager.ts       # Markdown + SQLite storage
│   ├── neonize/             # WhatsApp bot
│   │   ├── bot.py           # Main Neonize bot
│   │   └── bridge_client.py # Python bridge client
│   └── index.ts             # Main entry point
├── memory/                  # AI memory storage (auto-created)
│   └── {jid}/
│       ├── conversations.db
│       ├── chat_history.md
│       ├── agent_actions.md
│       └── notes/
├── start.js                 # Startup script
├── package.json
└── requirements.txt
```

## How It Works

### Direct Messages (DM)

1. User sends message on WhatsApp
2. Neonize receives and sends to bridge
3. Qwen instance processes message
4. Response automatically sent back to WhatsApp
5. **User can interrupt** - sends interrupt signal, kills current task

### Group Messages

1. Multiple users send messages
2. Messages queued in Qwen Manager
3. When agent idle, processes up to 10 messages
4. Qwen **MUST use whatsapp_send tool** to respond
5. Can reply to specific messages (swipe-to-reply)

### Memory System

All conversations saved automatically:

```
memory/1234567890/
├── conversations.db      # SQLite database
├── chat_history.md       # All messages
├── agent_actions.md      # Agent tool calls
└── notes/                # AI-created reference files
```

AI can:
- Search previous conversations
- Create custom notes
- Build databases using scripts
- Reference past conversations

## WhatsApp Tool

Qwen has access to `whatsapp_send` tool:

```typescript
{
  messages: [
    {
      to: "1234567890@s.whatsapp.net",
      text: "Hello!",
      type: "text",  // text, image, video, audio, document
      reply_to_message_id: "optional_message_id",
      image_mode: "preview",  // preview (inline) or document (downloadable)
      file_path: "/path/to/media.jpg",  // for media
      caption: "Optional caption"
    }
  ]
}
```

### Tool Usage

- **DMs**: Responses auto-sent, tool optional (for media/status)
- **Groups**: Tool REQUIRED to send any message
- **Max 10 messages** per tool call

## Configuration

### Ports

Using obscure ports to avoid conflicts:
- Bridge Server: `18970`
- Response Listener: `18971`

### Environment Variables

```bash
BRIDGE_URL=ws://localhost:18970  # Optional, defaults to localhost
```

## Session Management

### Clear Session

User sends: `clear`, `reset`, or `clear session`
- Qwen instance closed
- Memory folder deleted
- New instance created on next message

### Instance Lifecycle

- Instances persist until cleared or error
- Never timeout
- Survive restarts (with future session persistence)

## Development

### Adding Features

All code follows:
- SOLID principles
- DRY - no repetition
- Modular - small files (<100 lines)
- No unnecessary classes
- Clean separation of concerns

### Testing

Test DM flow:
```
1. Send message to bot on WhatsApp
2. Check terminal for processing logs
3. Receive response on WhatsApp
4. Send "clear" to reset
```

Test group flow:
```
1. Multiple users send messages
2. Watch queue build in terminal
3. See batch processing
4. Check replies on WhatsApp
```

## Troubleshooting

### Port Already in Use

```bash
# Windows
netstat -ano | findstr :18970
taskkill /PID <PID> /F

# Linux/Mac
lsof -ti:18970 | xargs kill
```

### Python Dependencies

```bash
pip install --upgrade neonize websockets
```

### Node.js Dependencies

```bash
rm -rf node_modules package-lock.json
npm install
```

## License

Apache-2.0

## Credits

- [Neonize](https://github.com/krypton-byte/neonize) - WhatsApp Python library
- [@qwen-code/sdk](https://github.com/QwenLM/qwen-code) - Qwen Code SDK
