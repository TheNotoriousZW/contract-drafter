from pydantic import BaseModel
from ContractEnums import Status

class DraftRequest(BaseModel):
    lawyer: str
    client: str
    matter: str
    thread_id: str | None

class ReviseRequest(BaseModel):
    draft: DraftRequest
    status: Status
    revision: str
