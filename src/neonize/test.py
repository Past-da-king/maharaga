"""Test script for WhatsApp Bridge System"""

import asyncio
import json
from bridge_client import BridgeClient


async def test_bridge():
    """Test the bridge connection"""
    print("Testing Bridge Connection...")
    
    client = BridgeClient()
    
    try:
        await client.connect()
        print("Connected to bridge")
        
        # Test message
        test_message = {
            'type': 'message',
            'chat_id': 'test@s.whatsapp.net',
            'sender': 'test@s.whatsapp.net',
            'is_group': False,
            'content': 'Hello, this is a test!',
            'timestamp': 1234567890
        }
        
        await client.send_message(test_message)
        print("Test message sent")
        
        await asyncio.sleep(2)
        
    except Exception as e:
        print(f"Test failed: {e}")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(test_bridge())
