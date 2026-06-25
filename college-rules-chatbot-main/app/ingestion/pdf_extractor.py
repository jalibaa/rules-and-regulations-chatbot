import fitz  # PyMuPDF

def extract_text_with_layout(pdf_path: str) -> list[dict]:
    """Returns pages with text and bounding boxes preserved."""
    doc = fitz.open(pdf_path)
    pages = []
    for page_num, page in enumerate(doc):
        blocks = page.get_text("blocks")  # preserves spatial layout
        text = page.get_text("text")
        pages.append({
            "page": page_num + 1,
            "text": text,
            "blocks": blocks
        })
    doc.close()
    return pages