from pydantic import BaseModel
from datetime import datetime

class EmailSync(BaseModel):
    uid: str
    assunto: str 
    remetente: str
    data: datetime
    conteudo: str

class EmailSyncResponse(BaseModel):
    total_emails: int
    emails: list[EmailSync]

