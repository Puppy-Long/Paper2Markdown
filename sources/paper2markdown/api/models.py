from pydantic import BaseModel


class CreateRunResponse(BaseModel):
    run_id: str
    status_url: str
    pdf_url: str
    output_url: str
