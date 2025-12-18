import os
from pypdf import PdfReader
from typing import List, Dict

def extract_text_from_pdf(pdf_path: str) -> str:
    try:
        reader = PdfReader(pdf_path)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text
    except Exception as e:
        print(f"Error reading {pdf_path}: {e}")
        return ""

def ingest_lessons_from_directory(directory: str, engine) -> List[str]:
    ingested_files = []
    if not os.path.exists(directory):
        print(f"Directory not found: {directory}")
        return ingested_files

    print(f"Scanning directory: {directory}")
    for filename in os.listdir(directory):
        if filename.lower().endswith('.pdf'):
            file_path = os.path.join(directory, filename)
            print(f"Processing {filename}...")
            text = extract_text_from_pdf(file_path)
            if text.strip():
                metadata = {'title': filename, 'source': 'pdf_ingestion'}
                engine.process_educational_content(text, content_type='lesson', metadata=metadata)
                ingested_files.append(filename)
                print(f"Successfully ingested {filename}")
            else:
                print(f"Skipping empty or unreadable file: {filename}")
    
    return ingested_files
