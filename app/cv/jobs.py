"""SQLite-backed durable queue for a SINGLE worker process."""
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from .config import settings
from .storage import prepare

SCHEMA='''
CREATE TABLE IF NOT EXISTS batches (
 batch_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
 document_id TEXT PRIMARY KEY, batch_id TEXT NOT NULL, filename TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'QUEUED', result_id TEXT UNIQUE,
 error TEXT, attempts INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL,
 FOREIGN KEY(batch_id) REFERENCES batches(batch_id)
);
CREATE INDEX IF NOT EXISTS idx_documents_batch ON documents(batch_id);
CREATE INDEX IF NOT EXISTS idx_documents_queue ON documents(status,updated_at);
CREATE INDEX IF NOT EXISTS idx_batches_history ON batches(owner_id,created_at DESC,batch_id DESC);
'''

@contextmanager
def connect():
    prepare()
    conn=sqlite3.connect(settings.db_path, timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    try: yield conn
    finally: conn.close()

def init():
    with connect() as db:
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        columns={r['name'] for r in db.execute('PRAGMA table_info(documents)')}
        for column in ('queued_at','started_at','finished_at'):
            if column not in columns:
                db.execute(f'ALTER TABLE documents ADD COLUMN {column} REAL')
        if 'error_code' not in columns:
            db.execute('ALTER TABLE documents ADD COLUMN error_code TEXT')
        db.commit()

def create_batch(batch_id, owner_id, files):
    now=time.time()
    with connect() as db:
        with db:
            db.execute('INSERT INTO batches VALUES (?,?,?)',(batch_id,owner_id,now))
            db.executemany('INSERT INTO documents(document_id,batch_id,filename,updated_at,queued_at) VALUES (?,?,?,?,?)',[(i,batch_id,n,now,now) for i,n in files])


def document_timing(record, now):
    queued=record['queued_at'];started=record['started_at'];finished=record['finished_at']
    def seconds(end, start):
        return round(max(0,end-start),3) if end is not None and start is not None else None
    return {'queue_wait_seconds':seconds(started if started is not None else now,queued),
            'processing_seconds':seconds(finished if finished is not None else now,started),
            'total_seconds':seconds(finished if finished is not None else now,queued)}

BATCH_STATUSES = ('queued', 'processing', 'completed', 'failed')
RETRYABLE_ERRORS = {'OCR_TEMPORARILY_UNAVAILABLE'}


def batch_summary(batch, counts):
    total = sum(counts.values())
    if counts['completed'] == total:
        status = 'COMPLETED'
    elif counts['completed'] + counts['failed'] == total:
        status = 'FINISHED_WITH_ERRORS'
    elif counts['processing'] or counts['completed'] or counts['failed']:
        status = 'PROCESSING'
    else:
        status = 'QUEUED'
    return {'batch_id': batch['batch_id'], 'status': status, 'total_documents': total,
            'created_at': datetime.fromtimestamp(batch['created_at'], timezone.utc).isoformat(),
            **counts}


def list_batches(owner_id, limit):
    with connect() as db:
        rows = db.execute('''
            WITH recent AS (
                SELECT batch_id, created_at FROM batches WHERE owner_id=?
                ORDER BY created_at DESC, batch_id DESC LIMIT ?
            )
            SELECT recent.batch_id, recent.created_at,
                COUNT(CASE WHEN d.status='QUEUED' THEN 1 END) AS queued,
                COUNT(CASE WHEN d.status='PROCESSING' THEN 1 END) AS processing,
                COUNT(CASE WHEN d.status='COMPLETED' THEN 1 END) AS completed,
                COUNT(CASE WHEN d.status='FAILED' THEN 1 END) AS failed
            FROM recent LEFT JOIN documents d ON d.batch_id=recent.batch_id
            GROUP BY recent.batch_id, recent.created_at
            ORDER BY recent.created_at DESC, recent.batch_id DESC
        ''', (owner_id, limit)).fetchall()
    return [batch_summary(row, {status: row[status] for status in BATCH_STATUSES})
            for row in rows]


def get_batch(batch_id, owner_id):
    with connect() as db:
        b=db.execute('SELECT * FROM batches WHERE batch_id=? AND owner_id=?',(batch_id,owner_id)).fetchone()
        if not b: return None
        docs=[dict(r) for r in db.execute('SELECT document_id,filename,status,result_id,error,error_code,queued_at,started_at,finished_at FROM documents WHERE batch_id=? ORDER BY rowid',(batch_id,))]
    summary = batch_summary(b, {s: sum(doc['status'] == s.upper() for doc in docs) for s in BATCH_STATUSES})
    now=time.time()
    terminal=summary['status'] in ('COMPLETED','FINISHED_WITH_ERRORS')
    finished=[d['finished_at'] for d in docs]
    end=max(finished) if terminal and all(t is not None for t in finished) else None if terminal else now
    for doc in docs:
        if doc['status'] == 'FAILED' and doc['error_code'] is None:
            doc['error_code'] = ('AWS_CREDENTIALS_UNAVAILABLE'
                                 if (doc['error'] or '').startswith('NoCredentialsError:')
                                 else 'PROCESSING_FAILED')
        doc['retryable'] = doc['error_code'] in RETRYABLE_ERRORS
        doc['timing']=document_timing(doc,now)
        for column in ('queued_at','started_at','finished_at'):doc.pop(column)
    return {**summary,
            'elapsed_seconds':round(max(0,end-b['created_at']),3) if end is not None else None,'documents':docs}

def get_result_owner(result_id,owner_id):
    with connect() as db:
        r=db.execute('''SELECT d.batch_id,d.document_id,d.filename FROM documents d
            JOIN batches b ON b.batch_id=d.batch_id
            WHERE d.result_id=? AND d.status='COMPLETED' AND b.owner_id=?''',(result_id,owner_id)).fetchone()
        return dict(r) if r else None

def claim():
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute("SELECT document_id,batch_id FROM documents WHERE status='QUEUED' ORDER BY updated_at LIMIT 1").fetchone()
        if row:
            now=time.time()
            db.execute("UPDATE documents SET status='PROCESSING', attempts=attempts+1, updated_at=?, started_at=?, finished_at=NULL WHERE document_id=?",(now,now,row['document_id']))
        db.commit()
        return dict(row) if row else None

def finish(document_id,result_id=None,error=None,error_code=None):
    with connect() as db:
        with db:
            now=time.time()
            db.execute('UPDATE documents SET status=?,result_id=?,error=?,error_code=?,updated_at=?,finished_at=? WHERE document_id=?',('FAILED' if error or error_code else 'COMPLETED',result_id,error,error_code,now,now,document_id))

def recover_interrupted():
    # Run only on startup of the exclusive CV worker, not when the API starts.
    with connect() as db:
        with db:
            now=time.time()
            db.execute("UPDATE documents SET status='QUEUED',updated_at=?,queued_at=?,started_at=NULL,finished_at=NULL WHERE status='PROCESSING'",(now,now))

def retry_document(batch_id, document_id, owner_id):
    with connect() as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            r=db.execute('''SELECT d.status FROM documents d JOIN batches b ON b.batch_id=d.batch_id
                WHERE d.document_id=? AND d.batch_id=? AND b.owner_id=?''',(document_id,batch_id,owner_id)).fetchone()
            if not r:return 'NOT_FOUND'
            if r['status']!='FAILED':return 'NOT_FAILED'
            now=time.time()
            db.execute("UPDATE documents SET status='QUEUED',error=NULL,error_code=NULL,result_id=NULL,updated_at=?,queued_at=?,started_at=NULL,finished_at=NULL WHERE document_id=?",(now,now,document_id))
            return 'QUEUED'

def expired_batches(cutoff):
    with connect() as db:
        return [dict(r) for r in db.execute('''SELECT b.batch_id FROM batches b
          WHERE b.created_at < ? AND NOT EXISTS (
            SELECT 1 FROM documents d WHERE d.batch_id=b.batch_id AND d.status IN ('QUEUED','PROCESSING'))''',(cutoff,))]

def remove_batch(batch_id):
    with connect() as db:
        with db:
            db.execute('DELETE FROM documents WHERE batch_id=?',(batch_id,))
            db.execute('DELETE FROM batches WHERE batch_id=?',(batch_id,))
