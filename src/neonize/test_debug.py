"""
Debug test to see what build_document_message returns
"""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from neonize.aioze.client import NewAClient

load_dotenv(Path(__file__).parent.parent.parent / '.env')

BOT_NAME = "maharaga-bot"
PDF_PATH = Path(__file__).parent.parent.parent / "temp" / "strat_edge_compliance_business_case.pdf"


async def test():
    client = NewAClient(BOT_NAME)
    
    # Don't connect, just test the method
    pdf_data = PDF_PATH.read_bytes()
    
    print("Testing build_document_message...")
    doc_msg = client.build_document_message(
        pdf_data,
        filename=PDF_PATH.name,
        caption="Test",
        mimetype="application/pdf"
    )
    
    print(f"Type of doc_msg: {type(doc_msg)}")
    print(f"doc_msg: {doc_msg}")
    print(f"Has SerializeToString: {hasattr(doc_msg, 'SerializeToString')}")
    
    if hasattr(doc_msg, '__dict__'):
        print(f"Attributes: {doc_msg.__dict__}")


if __name__ == "__main__":
    asyncio.run(test())
