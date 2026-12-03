"""Private local PDF and result storage; never expose filesystem paths in APIs."""
import json
import os
from pathlib import Path
from .config import settings


def prepare():
    settings.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try: settings.data_dir.chmod(0o700)
    except OSError: pass


def file_path(batch_id: str, document_id: str) -> Path:
    return settings.data_dir / batch_id / 'uploads' / (document_id + '.pdf')


def result_path(batch_id: str, document_id: str) -> Path:
    return settings.data_dir / batch_id / 'results' / (document_id + '.json')


def store_pdf(batch_id: str, document_id: str, source: Path):
    destination=file_path(batch_id,document_id)
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source,destination)
    destination.chmod(0o600)
    return destination


def save_json(batch_id: str, document_id: str, value: dict):
    target=result_path(batch_id,document_id)
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_suffix('.tmp')
    with open(temp,'w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2)
        stream.flush();os.fsync(stream.fileno())
    temp.chmod(0o600)
    os.replace(temp,target)


def load_json(batch_id: str, document_id: str):
    with result_path(batch_id,document_id).open(encoding='utf-8') as f:
        return json.load(f)
