"""WhatsApp Bot using Neonize + Bridge to Qwen"""

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from neonize.aioze.client import NewAClient
from neonize.aioze.events import MessageEv, ConnectedEv
from neonize.utils.jid import build_jid

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bridge_client import BridgeClient

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.env'))

# Setup logging to both console AND file for persistent error tracking
LOG_DIR = Path(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'logs')
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / 'bot_errors.log'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.StreamHandler(),  # Console output
        logging.FileHandler(LOG_FILE, encoding='utf-8')  # Persistent file output
    ]
)
logger = logging.getLogger(__name__)
logger.info(f"📝 Error logging enabled: {LOG_FILE}")

# Constants
BOT_NAME = "maharaga-bot"
TEMP_DIR = Path("./temp")
GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')
GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class MediaDownloadError(Exception):
    """Raised when media download fails."""
    pass


class VoiceTranscriptionError(Exception):
    """Raised when voice transcription fails."""
    pass


def ensure_temp_dir() -> Path:
    """Create temp directory if it doesn't exist."""
    TEMP_DIR.mkdir(exist_ok=True)
    return TEMP_DIR


def generate_temp_filename(extension: str) -> Path:
    """Generate unique temp filename using UUID to prevent collisions."""
    unique_id = uuid.uuid4().hex[:8]
    return ensure_temp_dir() / f"{unique_id}.{extension}"


async def convert_ogg_to_wav(ogg_path: Path, wav_path: Path) -> None:
    """Convert OGG Opus audio to WAV format for Groq API.
    
    Tries ffmpeg first, falls back to pydub.
    """
    import subprocess
    
    try:
        result = subprocess.run(
            ['ffmpeg', '-y', '-i', str(ogg_path), '-ar', '16000', '-ac', '1', str(wav_path)],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, 'ffmpeg', stderr=result.stderr)
    except (FileNotFoundError, subprocess.CalledProcessError) as e:
        logger.warning(f"ffmpeg failed ({e}), trying pydub")
        try:
            from pydub import AudioSegment
            audio = AudioSegment.from_file(str(ogg_path), format='ogg')
            audio = audio.set_frame_rate(16000).set_channels(1)
            audio.export(str(wav_path), format='wav')
        except ImportError:
            logger.warning("pydub not available, using original file")
            import shutil
            shutil.copy2(ogg_path, wav_path)


async def transcribe_audio_file(audio_path: Path) -> str:
    """Transcribe audio file using Groq Whisper API."""
    import httpx
    
    if not GROQ_API_KEY:
        raise VoiceTranscriptionError("GROQ_API_KEY not configured")
    
    # Convert to WAV if needed
    wav_path = audio_path.with_suffix('.wav') if audio_path.suffix != '.wav' else audio_path
    if wav_path != audio_path:
        await convert_ogg_to_wav(audio_path, wav_path)
    
    try:
        file_ext = wav_path.suffix.lstrip('.')
        mime_type = f'audio/{file_ext}' if file_ext in ['wav', 'mp3', 'ogg'] else 'audio/wav'
        
        logger.info(f"Transcribing {wav_path} ({wav_path.stat().st_size} bytes)")
        
        with open(wav_path, 'rb') as f:
            files = {
                "file": (f"audio.{file_ext}", f, mime_type),
                "model": (None, "whisper-large-v3"),
            }
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    GROQ_TRANSCRIBE_URL,
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    files=files
                )
                response.raise_for_status()
                data = response.json()
        
        text = data.get('text', '').strip()
        if not text:
            raise VoiceTranscriptionError("No speech detected")
        
        return text
        
    except httpx.HTTPError as e:
        raise VoiceTranscriptionError(f"Groq API error: {e}")
    finally:
        # Clean up converted file
        if wav_path != audio_path and wav_path.exists():
            wav_path.unlink(missing_ok=True)


class WhatsAppBot:
    """Main WhatsApp bot that connects to Neonize and bridges to Qwen."""

    def __init__(self):
        self.client = NewAClient(BOT_NAME)
        self.bridge = BridgeClient()

    async def initialize(self):
        """Setup event handlers and connect to bridge."""
        self.client.event(ConnectedEv)(self.on_connected)
        self.client.event(MessageEv)(self.on_message)

        await self.bridge.connect()
        await self.bridge.start_response_listener(self)

    async def on_connected(self, client: NewAClient, event: ConnectedEv):
        """Handle successful WhatsApp connection."""
        logger.info(f"Bot connected to WhatsApp - Device: {event.device}")

    @staticmethod
    def _extract_jid_string(jid_obj: Any) -> str:
        """Extract clean JID string from JID object."""
        try:
            user = getattr(jid_obj, 'User', '')
            server = getattr(jid_obj, 'Server', '')
            if user and server:
                return f"{user}@{server}"
            return str(jid_obj)
        except Exception:
            return str(jid_obj)

    async def _download_media(self, msg, media_type: str) -> Path:
        """Download media from the entire message using Neonize's download_any.

        Neonize's download_any extracts media from the full Message protobuf.
        It inspects the message internally to find the right media component.

        Args:
            msg: The full Message object (NOT a sub-component like msg.audioMessage)
            media_type: Type identifier for logging (image, audio, video, document)

        Returns:
            Path to downloaded file
        """
        # Determine file extension from the message component
        component = getattr(msg, f'{media_type}Message', None)
        mime_type = getattr(component, 'mimetype', '') if component else ''
        if mime_type and '/' in mime_type:
            ext = mime_type.split('/')[-1].split(';')[0]
        else:
            ext_map = {'image': 'jpg', 'audio': 'ogg', 'video': 'mp4', 'document': 'bin'}
            ext = ext_map.get(media_type, 'bin')

        # Download from the FULL message - Neonize finds the media internally
        media_data = await self.client.download_any(msg)
        if not media_data:
            raise MediaDownloadError(f"No media data returned for {media_type}")

        # Save with unique filename
        file_path = generate_temp_filename(ext)
        file_path.write_bytes(media_data)

        logger.info(f"Downloaded {media_type} ({len(media_data)} bytes) -> {file_path}")
        return file_path

    async def _handle_image(self, msg) -> str:
        """Download image and return file path with caption."""
        if not hasattr(msg, 'imageMessage') or not msg.imageMessage:
            return "[Image - no image data]"

        try:
            image_path = await self._download_media(msg, 'image')
            caption = getattr(msg.imageMessage, 'caption', '')

            result = f"[Image saved at: {image_path.absolute()}]"
            if caption:
                result += f" Caption: {caption}"
            return result

        except MediaDownloadError as e:
            logger.error(f"Image download failed: {e}")
            return f"[Image - download failed]"
        except Exception as e:
            logger.error(f"Image download failed: {e}", exc_info=True)
            return f"[Image - download failed]"

    async def _handle_audio(self, msg) -> str:
        """Download and transcribe voice/audio message."""
        if not hasattr(msg, 'audioMessage') or not msg.audioMessage:
            return "[Voice - no audio data]"

        audio_path = None
        try:
            audio_path = await self._download_media(msg, 'audio')
            transcription = await transcribe_audio_file(audio_path)

            logger.info(f"Transcribed voice: {transcription[:100]}")
            return transcription

        except VoiceTranscriptionError as e:
            logger.error(f"Voice transcription failed: {e}")
            return f"[Voice note - transcription failed]"
        except MediaDownloadError as e:
            logger.error(f"Voice download failed: {e}")
            return f"[Voice note - download failed]"
        except Exception as e:
            logger.error(f"Voice download failed: {e}", exc_info=True)
            return f"[Voice note - download failed]"
        finally:
            if audio_path and audio_path.exists():
                audio_path.unlink(missing_ok=True)

    async def _handle_video(self, msg) -> str:
        """Download video and return file path with caption."""
        if not hasattr(msg, 'videoMessage') or not msg.videoMessage:
            return "[Video - no video data]"

        try:
            video_path = await self._download_media(msg, 'video')
            caption = getattr(msg.videoMessage, 'caption', '')

            result = f"[Video saved at: {video_path.absolute()}]"
            if caption:
                result += f" Caption: {caption}"
            return result

        except MediaDownloadError as e:
            logger.error(f"Video download failed: {e}")
            return f"[Video - download failed]"
        except Exception as e:
            logger.error(f"Video download failed: {e}", exc_info=True)
            return f"[Video - download failed]"

    async def _handle_document(self, msg) -> str:
        """Download document and return file path with caption."""
        if not hasattr(msg, 'documentMessage') or not msg.documentMessage:
            return "[Document - no document data]"

        try:
            doc_path = await self._download_media(msg, 'document')
            filename = getattr(msg.documentMessage, 'fileName', 'document')
            caption = getattr(msg.documentMessage, 'caption', '')

            # Rename to original filename
            final_path = doc_path.with_name(f"{doc_path.stem}_{filename}")
            doc_path.rename(final_path)

            result = f"[Document saved at: {final_path.absolute()}]"
            if caption:
                result += f" Caption: {caption}"
            return result

        except MediaDownloadError as e:
            logger.error(f"Document download failed: {e}")
            return f"[Document - download failed]"
        except Exception as e:
            logger.error(f"Document download failed: {e}", exc_info=True)
            return f"[Document - download failed]"

    def _detect_message_type(self, msg) -> str:
        """Detect message type by checking for media components.

        Uses HasField() when available (protobuf method) for reliable detection.
        Falls back to hasattr checks for safety.

        Order matters: Voice notes often have BOTH audioMessage AND imageMessage (thumbnail).
        Check audio BEFORE image to avoid treating voice notes as images.
        """
        def has_field(obj, field_name):
            if hasattr(obj, 'HasField'):
                try:
                    return obj.HasField(field_name)
                except ValueError:
                    pass
            return getattr(obj, field_name, None) is not None

        # Check audio FIRST (voice notes often have image thumbnails too)
        if has_field(msg, 'audioMessage'):
            return 'audio'

        if has_field(msg, 'documentMessage'):
            return 'document'

        if has_field(msg, 'videoMessage'):
            return 'video'

        if has_field(msg, 'imageMessage'):
            return 'image'

        if has_field(msg, 'stickerMessage'):
            return 'sticker'

        if has_field(msg, 'contactMessage'):
            return 'contact'

        return 'unknown'

    async def _process_media_message(self, msg, msg_type: str) -> str:
        """Route media message to appropriate handler.

        Passes the FULL message object to handlers - download_any needs it.
        """
        handlers = {
            'document': self._handle_document,
            'audio': self._handle_audio,
            'video': self._handle_video,
            'image': self._handle_image,
            'sticker': lambda m: "[Sticker received]",
        }

        handler = handlers.get(msg_type)
        if handler:
            return await handler(msg)

        logger.warning(f"Unknown message type: {msg_type}")
        return ""

    def _is_group_chat(self, sender_jid: str, chat_jid: str) -> bool:
        """Determine if message is from group chat."""
        return chat_jid != sender_jid and chat_jid and "g.us" in chat_jid

    def _build_bridge_message(
        self, 
        msg_type: str, 
        chat_jid: str, 
        sender_jid: str, 
        is_group: bool, 
        content: str, 
        message_id: str
    ) -> dict:
        """Build standardized bridge message payload."""
        return {
            'type': msg_type,
            'chat_id': chat_jid if is_group else sender_jid,
            'sender': sender_jid,
            'is_group': is_group,
            'content': content,
            'message_id': message_id,
            'timestamp': int(datetime.now().timestamp())
        }

    async def on_message(self, client: NewAClient, event: MessageEv):
        """Handle incoming WhatsApp messages."""
        try:
            # Extract basic info
            message_text = event.Message.conversation or ""
            sender_jid = self._extract_jid_string(event.Info.MessageSource.Sender)
            chat_jid = self._extract_jid_string(event.Info.MessageSource.Chat)
            message_id = str(event.Info.ID)
            is_group = self._is_group_chat(sender_jid, chat_jid)

            # Handle media or text
            if not message_text:
                msg_type = self._detect_message_type(event.Message)
                logger.info(f"{msg_type.upper()} from {sender_jid}")
                message_text = await self._process_media_message(event.Message, msg_type)
                
                if not message_text:
                    return

            logger.info(
                f"{'[GROUP]' if is_group else '[DM]'} | From: {sender_jid} | Chat: {chat_jid}\n"
                f"Message: {message_text[:100]}{'...' if len(message_text) > 100 else ''}"
            )

            # Handle commands
            if message_text.lower() in ['clear', 'reset', 'clear session']:
                await self.bridge.send_message(
                    self._build_bridge_message('clear', chat_jid, sender_jid, is_group, message_text, message_id)
                )
                await client.send_message(chat_jid, "Session cleared!")
                return

            if not is_group and message_text.lower() in ['stop', 'interrupt', 'cancel']:
                await self.bridge.send_message(
                    self._build_bridge_message('interrupt', sender_jid, sender_jid, False, message_text, message_id)
                )
                return

            # Forward to Qwen Manager
            await self.bridge.send_message(
                self._build_bridge_message('message', chat_jid, sender_jid, is_group, message_text, message_id)
            )

        except Exception as e:
            logger.error(f"Error handling message: {e}", exc_info=True)

    async def handle_response(
        self,
        chat_jid: str,
        text: str = "",
        msg_type: str = "text",
        file_path: str = None,
        caption: str = None,
        image_mode: str = "preview",
        reply_to_id: str = None
    ):
        """Send response from Qwen back to WhatsApp. Supports text, image, video, audio, document."""
        import traceback
        
        try:
            logger.info(f"📨 HANDLE_RESPONSE CALLED")
            logger.info(f"📨 chat_jid: {chat_jid}")
            logger.info(f"📨 msg_type: {msg_type}")
            logger.info(f"📨 file_path: {file_path}")
            logger.info(f"📨 caption: {caption}")
            logger.info(f"📨 text length: {len(text) if text else 0}")
            
            user = chat_jid.split('@')[0]
            server = chat_jid.split('@')[1] if '@' in chat_jid else 's.whatsapp.net'

            jid = build_jid(user, server)
            logger.info(f"📨 Built JID: {jid}")

            if msg_type == "text":
                logger.info(f"📨 Sending text response...")
                result = await self.client.send_message(jid, text)
                logger.info(f"✅ Text response sent - result: {result}")

            elif msg_type == "document" and file_path:
                logger.info(f"📨 Sending document: {file_path}")
                result = await self._send_document(jid, file_path, caption or text)
                logger.info(f"✅ Document sent - result: {result}")

            elif msg_type == "image" and file_path:
                logger.info(f"📨 Sending image: {file_path}")
                result = await self._send_image(jid, file_path, caption or "")
                logger.info(f"✅ Image sent - result: {result}")

            elif msg_type == "video" and file_path:
                logger.info(f"📨 Sending video: {file_path}")
                result = await self._send_video(jid, file_path, caption or "")
                logger.info(f"✅ Video sent - result: {result}")

            elif msg_type == "audio" and file_path:
                logger.info(f"📨 Sending audio: {file_path}")
                result = await self._send_audio(jid, file_path)
                logger.info(f"✅ Audio sent - result: {result}")

            else:
                # Fallback to text
                logger.warning(f"⚠️ Unsupported type '{msg_type}' or missing file_path, falling back to text")
                logger.warning(f"⚠️ file_path is: {file_path}")
                result = await self.client.send_message(jid, text)
                logger.info(f"✅ Text fallback sent - result: {result}")

        except Exception as e:
            logger.error(f"❌ Error in handle_response: {e}")
            logger.error(f"❌ Traceback: {traceback.format_exc()}")
            logger.error(f"❌ Parameters were: chat_jid={chat_jid}, msg_type={msg_type}, file_path={file_path}")

    async def _send_document(self, jid, file_path: str, caption: str = ""):
        """Send a document file via WhatsApp."""
        import os
        import traceback
        from pathlib import Path

        try:
            logger.info(f"📄 DOCUMENT SEND START: {file_path}")
            
            path = Path(file_path)
            logger.info(f"📄 Path exists check: {path.exists()}")
            logger.info(f"📄 Absolute path: {path.absolute()}")
            
            if not path.exists():
                logger.error(f"❌ Document file not found: {file_path}")
                return await self.client.send_message(jid, f"Error: File not found - {path.name}")

            file_size = path.stat().st_size
            logger.info(f"📄 File size: {file_size} bytes ({file_size / 1024:.2f} KB)")
            
            # Check file size limit (WhatsApp limit ~100MB for documents)
            if file_size > 100 * 1024 * 1024:
                logger.error(f"❌ File too large: {file_size} bytes (max 100MB)")
                return await self.client.send_message(jid, f"Error: File too large ({file_size / 1024 / 1024:.1f}MB)")

            logger.info(f"📄 Reading file data...")
            file_data = path.read_bytes()
            logger.info(f"📄 File data read: {len(file_data)} bytes")
            
            filename = path.name
            mime_type = self._guess_mime_type(path)
            logger.info(f"📄 Filename: {filename}, MIME: {mime_type}")

            logger.info(f"📄 Building document message...")
            doc_msg = await self.client.build_document_message(
                file_data,
                filename=filename,
                caption=caption,
                mimetype=mime_type  # Fixed: mimetype not mime_type
            )
            logger.info(f"📄 Document message built successfully")

            logger.info(f"📄 Sending message to {jid}...")
            result = await self.client.send_message(jid, message=doc_msg)
            logger.info(f"✅ Document sent successfully - result: {result}")
            return result
            
        except FileNotFoundError as e:
            logger.error(f"❌ FileNotFoundError in _send_document: {e}")
            logger.error(f"❌ Traceback: {traceback.format_exc()}")
            return await self.client.send_message(jid, f"Error: File not found - {file_path}")
        except Exception as e:
            logger.error(f"❌ Unexpected error in _send_document: {e}")
            logger.error(f"❌ Traceback: {traceback.format_exc()}")
            logger.error(f"❌ File path was: {file_path}")
            logger.error(f"❌ JID was: {jid}")
            return await self.client.send_message(jid, f"Error sending document: {str(e)}")

    async def _send_image(self, jid, file_path: str, caption: str = ""):
        """Send an image file via WhatsApp."""
        from pathlib import Path

        path = Path(file_path)
        if not path.exists():
            logger.error(f"Image file not found: {file_path}")
            return await self.client.send_message(jid, f"Error: File not found - {path.name}")

        file_data = path.read_bytes()
        mime_type = self._guess_mime_type(path)

        logger.info(f"Sending image: {path.name} ({len(file_data)} bytes)")

        image_msg = await self.client.build_image_message(
            file_data,
            caption=caption,
            mimetype=mime_type  # Fixed: mimetype not mime_type
        )
        return await self.client.send_message(jid, message=image_msg)

    async def _send_video(self, jid, file_path: str, caption: str = ""):
        """Send a video file via WhatsApp."""
        from pathlib import Path

        path = Path(file_path)
        if not path.exists():
            logger.error(f"Video file not found: {file_path}")
            return await self.client.send_message(jid, f"Error: File not found - {path.name}")

        file_data = path.read_bytes()
        mime_type = self._guess_mime_type(path)

        logger.info(f"Sending video: {path.name} ({len(file_data)} bytes)")

        video_msg = await self.client.build_video_message(
            file_data,
            caption=caption,
            mimetype=mime_type  # Fixed: mimetype not mime_type
        )
        return await self.client.send_message(jid, message=video_msg)

    async def _send_audio(self, jid, file_path: str):
        """Send an audio file via WhatsApp."""
        from pathlib import Path

        path = Path(file_path)
        if not path.exists():
            logger.error(f"Audio file not found: {file_path}")
            return await self.client.send_message(jid, f"Error: File not found - {path.name}")

        file_data = path.read_bytes()
        mime_type = self._guess_mime_type(path)

        logger.info(f"Sending audio: {path.name} ({len(file_data)} bytes)")

        audio_msg = await self.client.build_audio_message(
            file_data,
            mimetype=mime_type  # Fixed: mimetype not mime_type
        )
        return await self.client.send_message(jid, message=audio_msg)

    @staticmethod
    def _guess_mime_type(path: Path) -> str:
        """Guess MIME type from file extension."""
        ext = path.suffix.lower()
        mime_map = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.ppt': 'application/vnd.ms-powerpoint',
            '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            '.txt': 'text/plain',
            '.csv': 'text/csv',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.webp': 'image/webp',
            '.mp4': 'video/mp4',
            '.avi': 'video/x-msvideo',
            '.mov': 'video/quicktime',
            '.mp3': 'audio/mpeg',
            '.ogg': 'audio/ogg',
            '.wav': 'audio/wav',
            '.zip': 'application/zip',
            '.rar': 'application/x-rar-compressed',
        }
        return mime_map.get(ext, 'application/octet-stream')

    async def run(self):
        """Start the WhatsApp bot."""
        logger.info("Starting WhatsApp Bot...")
        await self.initialize()
        await self.client.connect()
        
        # Start idle loop with restart signal checking
        logger.info("Bot is now idle and listening for messages...")
        logger.info(f"Restart signal file: {Path('./logs/restart.signal').absolute()}")
        
        RESTART_SIGNAL = Path('./logs/restart.signal')
        last_check_time = 0
        
        while True:
            # Check for restart signal every 5 seconds
            try:
                if RESTART_SIGNAL.exists():
                    signal_time = float(RESTART_SIGNAL.read_text())
                    if signal_time > last_check_time:
                        logger.info("🔄 RESTART SIGNAL DETECTED - Restarting bot...")
                        last_check_time = signal_time
                        RESTART_SIGNAL.unlink(missing_ok=True)
                        
                        # Graceful disconnect
                        logger.info("Disconnecting from WhatsApp...")
                        await self.client.disconnect()
                        logger.info("Disconnected. Reconnecting...")
                        
                        # Reconnect
                        await self.client.connect()
                        logger.info("✅ Bot restarted successfully!")
                        
            except Exception as e:
                logger.error(f"Error checking restart signal: {e}")
            
            # Wait 5 seconds before next check
            await asyncio.sleep(5)


async def main():
    bot = WhatsAppBot()
    await bot.run()


if __name__ == "__main__":
    asyncio.run(main())
