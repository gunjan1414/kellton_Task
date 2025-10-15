# app/main.py
import os
import uuid
import shutil
from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional
import pdfplumber
import docx
import tempfile

# AI client placeholder (OpenAI or local)
from .ai_agent import analyze_text, rewrite_text

STORAGE_DIR = os.getenv("STORAGE_DIR", "/tmp/doc_service")
os.makedirs(STORAGE_DIR, exist_ok=True)

app = FastAPI(title="Doc Compliance Service")

MAX_UPLOAD_SIZE = 20 * 1024 * 1024  # 20 MB

class ReportResponse(BaseModel):
    report_id: str
    summary: str
    details: dict

def save_upload_to_file(upload_file: UploadFile) -> str:
    ext = os.path.splitext(upload_file.filename)[1].lower()
    if ext not in [".pdf", ".docx"]:
        raise HTTPException(status_code=400, detail="Only .pdf and .docx supported")
    contents = upload_file.file.read()
    if len(contents) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="File too large")
    file_id = str(uuid.uuid4())
    out_path = os.path.join(STORAGE_DIR, f"{file_id}{ext}")
    with open(out_path, "wb") as f:
        f.write(contents)
    return out_path

def extract_text_from_pdf(path: str) -> str:
    text_chunks = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_chunks.append(text)
    return "\n".join(text_chunks)

def extract_text_from_docx(path: str) -> str:
    doc = docx.Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text]
    return "\n".join(paragraphs)

@app.post("/upload", response_model=ReportResponse)
async def upload_and_analyze(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    # save file
    saved_path = save_upload_to_file(file)
    # extract text
    ext = os.path.splitext(saved_path)[1].lower()
    if ext == ".pdf":
        text = extract_text_from_pdf(saved_path)
    else:
        text = extract_text_from_docx(saved_path)

    if not text.strip():
        raise HTTPException(status_code=400, detail="No text extracted from document")
    # analyze with AI agent
    report = analyze_text(text)  # returns dict with summary & details
    report_id = str(uuid.uuid4())
    # persist report and original file path
    report_path = os.path.join(STORAGE_DIR, f"{report_id}_report.json")
    import json
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump({"report": report, "source_file": saved_path}, f, ensure_ascii=False, indent=2)
    return {"report_id": report_id, "summary": report.get("summary",""), "details": report.get("details", {})}

class ModifyRequest(BaseModel):
    report_id: str
    tone: Optional[str] = "neutral"
    max_changes: Optional[int] = 1000

@app.post("/upload/modify")
async def modify_document(req: ModifyRequest):
    import json
    report_path = os.path.join(STORAGE_DIR, f"{req.report_id}_report.json")
    if not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail="Report not found")

    with open(report_path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    source_file = payload["report"].get("source_file") or payload.get("source_file")
    if not source_file or not os.path.exists(source_file):
        raise HTTPException(status_code=400, detail="Source file missing")

    # re-extract text (or use cached)
    ext = os.path.splitext(source_file)[1].lower()
    if ext == ".pdf":
        text = extract_text_from_pdf(source_file)
    else:
        text = extract_text_from_docx(source_file)

    # request rewrite from AI
    revised_text = rewrite_text(text, tone=req.tone, max_changes=req.max_changes)

    # create a new docx for download (keep original format simple: produce docx)
    out_id = str(uuid.uuid4())
    out_path = os.path.join(STORAGE_DIR, f"{out_id}.docx")
    doc = docx.Document()
    for para in revised_text.split("\n"):
        doc.add_paragraph(para)
    doc.save(out_path)

    return {"file_id": out_id, "download_url": f"/download/{out_id}.docx"}

@app.get("/download/{file_id}")
def download(file_id: str):
    candidate = os.path.join(STORAGE_DIR, file_id)
    # if extless, try docx
    if not os.path.exists(candidate):
        # try with extension
        if os.path.exists(candidate + ".docx"):
            candidate = candidate + ".docx"
        elif os.path.exists(candidate + ".pdf"):
            candidate = candidate + ".pdf"
        else:
            raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(candidate, media_type="application/octet-stream", filename=os.path.basename(candidate))
