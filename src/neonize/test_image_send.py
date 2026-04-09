"""
Test Image Sending - Connect to existing bot session and send an image
"""
import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from neonize.aioze.client import NewAClient
from neonize.utils.jid import build_jid

# Load environment
load_dotenv(Path(__file__).parent.parent.parent / '.env')

BOT_NAME = "maharaga-bot"

# Find an image in Downloads
DOWNLOADS = Path.home() / "Downloads"
IMAGE_PATH = DOWNLOADS / "banner.png"

# Your phone number
TEST_RECIPIENT = build_jid("54696509239358", "s.whatsapp.net")


async def test_image_sending():
    """Test sending an image via the existing bot session"""
    print("=" * 60)
    print("Image Sending Test")
    print("=" * 60)

    # Find an image
    image_path = IMAGE_PATH
    if not image_path.exists():
        print(f"ERROR: Image not found at {image_path}")
        print("Searching for any image in Downloads...")
        for ext in ['*.png', '*.jpg', '*.jpeg', '*.webp']:
            images = list(DOWNLOADS.glob(ext))
            if images:
                image_path = images[0]
                print(f"Found: {image_path}")
                break
        else:
            print("No images found in Downloads")
            return

    print(f"Image found: {image_path}")
    print(f"Image size: {image_path.stat().st_size} bytes")

    # Read image data
    image_data = image_path.read_bytes()
    print(f"Image data read: {len(image_data)} bytes")

    # Create client - will connect to existing session
    client = NewAClient(BOT_NAME)

    try:
        print("Connecting to WhatsApp (using existing session)...")
        await client.connect()
        print("Connected!")

        # Build image message (no mimetype param - auto-detected)
        print("Building image message...")
        image_msg = await client.build_image_message(
            image_data,
            caption="Test image from test_image_send.py"
        )
        print(f"Image message built successfully! Type: {type(image_msg)}")

        # Send message
        print(f"Sending to {TEST_RECIPIENT}...")
        result = await client.send_message(TEST_RECIPIENT, message=image_msg)
        print(f"Image sent successfully! Result: {result}")

    except Exception as e:
        print(f"ERROR sending image: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await client.disconnect()
        print("Disconnected. Test complete.")


if __name__ == "__main__":
    asyncio.run(test_image_sending())
