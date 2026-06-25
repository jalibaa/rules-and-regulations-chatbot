from pydantic import BaseModel

class UploadResponse(BaseModel):
    status: str
    document_id: int
    document_name: str
    rules_ingested: int
    rules_skipped: int