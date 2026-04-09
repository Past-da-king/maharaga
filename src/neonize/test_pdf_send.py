"""
Test PDF Sending - Standalone script to test if PDFs can be sent
This runs independently of the main bot to isolate the issue
"""
import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from neonize.aioze.client import NewAClient
from neonize.aioze.events import ConnectedEv
from neonize.utils.jid import build_jid

# Load environment
load_dotenv(Path(__file__).parent.parent.parent / '.env')

BOT_NAME = "maharaga-bot"
PDF_PATH = Path(__file__).parent.parent.parent / "temp" / "strat_edge_compliance_business_case.pdf"

# Your phone number (replace with actual number)
TEST_RECIPIENT = build_jid("54696509239358", "s.whatsapp.net")


async def test_pdf_sending():
    """Test sending a PDF document"""
    print("=" * 60)
    print("PDF Sending Test")
    print("=" * 60)
    
    # Check if PDF exists
    if not PDF_PATH.exists():
        print(f"ERROR: PDF not found at {PDF_PATH}")
        return
    
    print(f"PDF found: {PDF_PATH}")
    print(f"PDF size: {PDF_PATH.stat().st_size} bytes")
    
    # Read PDF data
    pdf_data = PDF_PATH.read_bytes()
    print(f"PDF data read: {len(pdf_data)} bytes")
    
    # Create client
    client = NewAClient(BOT_NAME)
    
    @client.event(ConnectedEv)
    async def on_connected(client, event):
        print("Connected to WhatsApp!")
        
        try:
            # Build document message (async method - must await!)
            print("Building document message...")
            doc_msg = await client.build_document_message(
                pdf_data,
                filename=PDF_PATH.name,
                caption="Test PDF - Strat Edge Compliance Business Case",
                mimetype="application/pdf"  # Fixed: mimetype not mime_type
            )
            print(f"Document message built successfully! Type: {type(doc_msg)}")
            
            # Send message
            print(f"Sending to {TEST_RECIPIENT}...")
            result = await client.send_message(TEST_RECIPIENT, message=doc_msg)
            print(f"PDF sent successfully! Result: {result}")
            
        except Exception as e:
            print(f"ERROR sending PDF: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # Disconnect after sending
            await client.disconnect()
            print("Disconnected. Test complete.")
            sys.exit(0)
    
    try:
        print("Connecting to WhatsApp...")
        await client.connect()
        await client.idle()
    except Exception as e:
        print(f"Connection error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_pdf_sending())
