"""CV-only FastAPI application, imports NO certificate pipeline modules."""
import os
import tempfile
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from . import jobs
from .storage import store_pdf,load_json
from .pdf_processor import page_count

@asynccontextmanager
async def lifespan(_app):
    jobs.init()
    yield

app=FastAPI(title='Crew CV Extractor',version='1.0.0',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=list(settings.allowed_origins),allow_methods=['GET','POST'],allow_headers=['Content-Type'])


LOCAL_OWNER_ID = 'local'


@app.get('/health')
def health():return {'status':'ok','service':'cv'}

@app.post('/api/v1/cv/batches',status_code=202)
async def upload_batch(files:list[UploadFile]=File(...)):
    if not 1<=len(files)<=settings.max_files:raise HTTPException(413,f'Upload 1 to {settings.max_files} PDFs')
    batch_id=str(uuid.uuid4())
    staged=[]
    try:
        for upload in files:
            filename=Path(upload.filename or '').name
            if not filename.lower().endswith('.pdf'):raise HTTPException(400,'Only PDF files are supported')
            fd,name=tempfile.mkstemp(prefix='cv_upload_',dir=settings.data_dir)
            tmp=Path(name)
            staged.append((str(uuid.uuid4()),filename,tmp))
            total=0
            try:
                with os.fdopen(fd,'wb') as dst:
                    while chunk:=await upload.read(1024*1024):
                        total+=len(chunk)
                        if total>settings.max_file_mb*1024*1024:raise HTTPException(413,'Individual PDF exceeds file-size limit')
                        dst.write(chunk)
                with tmp.open('rb') as stream:
                    if stream.read(5)!=b'%PDF-':raise HTTPException(400,'Invalid PDF')
                page_count(tmp)
            except (ValueError,fitz.FileDataError) as exc:
                raise HTTPException(400,'Invalid or unsupported PDF') from exc
            finally: await upload.close()
        for document_id,_,temporary in staged:store_pdf(batch_id,document_id,temporary)
        jobs.create_batch(batch_id,LOCAL_OWNER_ID,[(i,n) for i,n,_ in staged])
    except Exception:
        import shutil
        for _,_,p in staged:p.unlink(missing_ok=True)
        shutil.rmtree(settings.data_dir/batch_id,ignore_errors=True)
        raise
    return {'batch_id':batch_id,'status':'QUEUED','total_documents':len(staged),'documents':[{'document_id':i,'filename':n,'status':'QUEUED'} for i,n,_ in staged]}

@app.get('/api/v1/cv/batches/{batch_id}')
def batch_status(batch_id:str):
    result=jobs.get_batch(batch_id,LOCAL_OWNER_ID)
    if not result:raise HTTPException(404,'Batch not found')
    return result

@app.get('/api/v1/cv/results/{result_id}')
def result(result_id:str):
    record=jobs.get_result_owner(result_id,LOCAL_OWNER_ID)
    if not record:raise HTTPException(404,'Result not found')
    try:return load_json(record['batch_id'],record['document_id'])
    except FileNotFoundError:raise HTTPException(503,'Result file temporarily unavailable')

@app.post('/api/v1/cv/batches/{batch_id}/documents/{document_id}/retry')
def retry(batch_id:str,document_id:str):
    state=jobs.retry_document(batch_id,document_id,LOCAL_OWNER_ID)
    if state=='NOT_FOUND':raise HTTPException(404,'Document not found')
    if state=='NOT_FAILED':raise HTTPException(409,'Only failed jobs can be retried')
    return {'batch_id':batch_id,'document_id':document_id,'status':'QUEUED'}
