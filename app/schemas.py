from pydantic import BaseModel
from datetime import datetime


class Token(BaseModel):
    access_token: str
    token_type: str


class AnalyzeResponse(BaseModel):
    sector: str
    report_markdown: str
    generated_at: datetime
