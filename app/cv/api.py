"""CV-only FastAPI application, imports NO certificate pipeline modules."""
import json
import os
import tempfile
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .config import settings
from . import jobs
from .storage import store_pdf,load_json
from .pdf_processor import page_count
from .normalizer import child_count_text, normalize_religion
from .document_names import normalize_document_name
from .ranks import rank

@asynccontextmanager
async def lifespan(_app):
    jobs.init()
    yield

app=FastAPI(title='Crew CV Extractor',version='1.0.0',lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_methods=['GET', 'POST'],
    allow_headers=['Content-Type'],
)


LOCAL_OWNER_ID = 'local'


class CVHTTPError(HTTPException):
    def __init__(self, status_code, error_code, detail):
        super().__init__(status_code, detail)
        self.error_code = error_code


@app.exception_handler(CVHTTPError)
async def cv_error(_request, exc):
    return JSONResponse({'detail': exc.detail, 'error_code': exc.error_code}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    response = await request_validation_exception_handler(request, exc)
    return JSONResponse({**json.loads(response.body), 'error_code': 'INVALID_REQUEST'}, status_code=response.status_code)


@app.get('/health')
def health():return {'status':'ok','service':'cv'}

@app.post('/api/v1/cv/batches',status_code=202)
async def upload_batch(files:list[UploadFile]=File(...)):
    if not 1<=len(files)<=settings.max_files:raise CVHTTPError(413,'FILE_COUNT_LIMIT',f'Upload 1 to {settings.max_files} PDFs')
    batch_id=str(uuid.uuid4())
    staged=[]
    try:
        for upload in files:
            filename=Path(upload.filename or '').name
            if not filename.lower().endswith('.pdf'):raise CVHTTPError(400,'UNSUPPORTED_FILE_TYPE','Only PDF files are supported')
            fd,name=tempfile.mkstemp(prefix='cv_upload_',dir=settings.data_dir)
            tmp=Path(name)
            staged.append((str(uuid.uuid4()),filename,tmp))
            total=0
            try:
                with os.fdopen(fd,'wb') as dst:
                    while chunk:=await upload.read(1024*1024):
                        total+=len(chunk)
                        if total>settings.max_file_mb*1024*1024:raise CVHTTPError(413,'FILE_TOO_LARGE','Individual PDF exceeds file-size limit')
                        dst.write(chunk)
                with tmp.open('rb') as stream:
                    if stream.read(5)!=b'%PDF-':raise CVHTTPError(400,'INVALID_PDF','Invalid PDF')
                page_count(tmp)
            except (ValueError,fitz.FileDataError) as exc:
                raise CVHTTPError(400,'INVALID_PDF','Invalid or unsupported PDF') from exc
            finally: await upload.close()
        for document_id,_,temporary in staged:store_pdf(batch_id,document_id,temporary)
        jobs.create_batch(batch_id,LOCAL_OWNER_ID,[(i,n) for i,n,_ in staged])
    except Exception:
        import shutil
        for _,_,p in staged:p.unlink(missing_ok=True)
        shutil.rmtree(settings.data_dir/batch_id,ignore_errors=True)
        raise
    return {'batch_id':batch_id,'status':'QUEUED','total_documents':len(staged),'documents':[{'document_id':i,'filename':n,'status':'QUEUED'} for i,n,_ in staged]}

@app.get('/api/v1/cv/batches')
def recent_batches():
    return {'batches': jobs.list_batches(LOCAL_OWNER_ID, limit=3), 'next_cursor': None}


@app.get('/api/v1/cv/batches/{batch_id}')
def batch_status(batch_id:str):
    result=jobs.get_batch(batch_id,LOCAL_OWNER_ID)
    if not result:raise CVHTTPError(404,'BATCH_NOT_FOUND','Batch not found')
    return result

@app.get('/api/v1/cv/results/{result_id}')
def result(result_id:str):
    record=jobs.get_result_owner(result_id,LOCAL_OWNER_ID)
    if not record:raise CVHTTPError(404,'RESULT_NOT_FOUND','Result not found')
    try:
        payload = load_json(record['batch_id'],record['document_id'])
    except FileNotFoundError:raise CVHTTPError(503,'RESULT_UNAVAILABLE','Result file temporarily unavailable')
    extracted = payload['extractedData']
    extracted['religion'] = normalize_religion(extracted.get('religion'))
    for qualification in extracted.get('qualifications', []):
        qualification['qualificationName'] = normalize_document_name(qualification.get('qualificationName'))
    extracted['noOfChild'] = child_count_text(extracted.get('noOfChild'))
    extracted['rank'] = rank(extracted.get('rank'))
    for experience in extracted.get('experience', []):
        experience['rankPosition'] = rank(experience.get('rankPosition'))
    return payload

@app.post('/api/v1/cv/batches/{batch_id}/documents/{document_id}/retry')
def retry(batch_id:str,document_id:str):
    state=jobs.retry_document(batch_id,document_id,LOCAL_OWNER_ID)
    if state=='NOT_FOUND':raise CVHTTPError(404,'DOCUMENT_NOT_FOUND','Document not found')
    if state=='NOT_FAILED':raise CVHTTPError(409,'DOCUMENT_NOT_FAILED','Only failed jobs can be retried')
    return {'batch_id':batch_id,'document_id':document_id,'status':'QUEUED'}
