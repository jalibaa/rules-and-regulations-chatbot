# College Rules Chatbot - Backend

## Requirements
- Python 3.11+
- Ollama (https://ollama.com/download)

## Setup

1. Install Ollama and pull model:
   ollama pull mistral

2. Create virtual environment:
   python -m venv venv
   venv\Scripts\activate

3. Install dependencies:
   pip install -r requirements.txt

4. Place college PDF in data/uploads/

5. Run ingestion (first time only):
   py test_pdf.py

6. Start server:
   uvicorn app.main:app --reload

## API
- Docs: http://localhost:8000/docs
- Admin key: admin-secret-key-2024