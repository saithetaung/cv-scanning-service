"""Synchronous Textract caller, with quota-aware rate limiting and retry."""
import random
import threading
import time
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from .config import settings

_lock=threading.Lock()
_next_at=0.0

def throttle():
    global _next_at
    with _lock:
        now=time.monotonic()
        delay=max(0,_next_at-now)
        _next_at=max(now,_next_at)+1/max(settings.textract_tps,0.01)
    if delay:time.sleep(delay)

def analyze(image_bytes: bytes, client=None):
    for attempt in range(4):
        throttle()
        try:
            # A fresh SDK session rereads the profile after an external `aws login`.
            active_client = client if client is not None else boto3.Session().client(
                'textract', region_name=settings.region,
                config=Config(retries={'max_attempts':3,'mode':'standard'},connect_timeout=10,read_timeout=90),
            )
            return active_client.analyze_document(Document={'Bytes':image_bytes},FeatureTypes=['TABLES','FORMS','LAYOUT'])
        except ClientError as e:
            code=e.response.get('Error',{}).get('Code','')
            if code not in {'ThrottlingException','ProvisionedThroughputExceededException','LimitExceededException','InternalServerError'} or attempt==3:raise
        except (BotoCoreError,TimeoutError):
            if attempt==3:raise
        time.sleep(min(12,2**attempt+random.random()))
    raise RuntimeError('Textract retries exhausted')
