"""Exclusive standalone CV worker. Run as a distinct OS process."""
import argparse
import logging
import threading
import os
from contextlib import contextmanager
import time
from concurrent.futures import ThreadPoolExecutor
from botocore.exceptions import ClientError, ConnectionError as AWSConnectionError, NoCredentialsError, PartialCredentialsError, ReadTimeoutError
from . import jobs
from .service import process
from .config import settings

log=logging.getLogger('cv.worker')


def processing_error_code(exc):
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return 'AWS_CREDENTIALS_UNAVAILABLE'
    if isinstance(exc, (AWSConnectionError, ReadTimeoutError, TimeoutError)):
        return 'OCR_TEMPORARILY_UNAVAILABLE'
    if isinstance(exc, ClientError):
        code = exc.response.get('Error', {}).get('Code')
        if code in {'ThrottlingException', 'ProvisionedThroughputExceededException',
                    'LimitExceededException', 'InternalServerError', 'ServiceUnavailableException'}:
            return 'OCR_TEMPORARILY_UNAVAILABLE'
        if code in {'ExpiredToken', 'ExpiredTokenException', 'UnrecognizedClientException'}:
            return 'AWS_CREDENTIALS_UNAVAILABLE'
        if code in {'AccessDeniedException', 'AccessDenied'}:
            return 'OCR_ACCESS_DENIED'
        if code in {'BadDocumentException', 'UnsupportedDocumentException', 'DocumentTooLargeException'}:
            return 'OCR_DOCUMENT_REJECTED'
    return 'PROCESSING_FAILED'


def execute(job):
    try:
        process(job['batch_id'],job['document_id'])
        jobs.finish(job['document_id'],result_id=job['document_id'])
    except Exception as exc:
        # No CV contents / document OCR text in logs or UI errors.
        log.exception('CV processing failed document_id=%s',job['document_id'])
        jobs.finish(job['document_id'], error=f'{type(exc).__name__}: Processing failed',
                    error_code=processing_error_code(exc))

@contextmanager
def exclusive_worker():
    """Cross-platform advisory lock for one worker process per local SQLite database."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    path=settings.data_dir / 'worker.lock'
    with open(path,'a+b') as handle:
        handle.seek(0)
        handle.write(b'0')
        handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            try: msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise RuntimeError('CV worker already running') from exc
            try:yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:raise RuntimeError('CV worker already running') from exc
            try:yield
            finally:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)

def run():
    with exclusive_worker():
        _run_locked()

def _run_locked():
    jobs.init()
    jobs.recover_interrupted()
    stop=threading.Event()
    log.info('Starting CV worker with %d document threads',settings.concurrency)
    with ThreadPoolExecutor(max_workers=settings.concurrency) as pool:
        in_flight=set()
        try:
            while not stop.is_set():
                completed={f for f in in_flight if f.done()}
                for future in completed:
                    try:future.result()
                    except Exception:log.exception('Uncaught worker task exception')
                in_flight-=completed
                while len(in_flight)<settings.concurrency:
                    job=jobs.claim()
                    if not job:break
                    in_flight.add(pool.submit(execute,job))
                if not in_flight:time.sleep(1.0)
                else:time.sleep(0.25)
        except KeyboardInterrupt:log.info('Worker stopping; active jobs will finish')

def cleanup():
    import shutil
    cutoff=time.time()-settings.retention_hours*3600
    for rec in jobs.expired_batches(cutoff):
        batch_id=rec['batch_id']
        # Retention should be agreed with UI; no automatic cleanup of in-flight jobs.
        shutil.rmtree(settings.data_dir / batch_id,ignore_errors=True)
        jobs.remove_batch(batch_id)

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=['run','cleanup'],nargs='?',default='run')
    args=p.parse_args()
    cleanup() if args.command=='cleanup' else run()
