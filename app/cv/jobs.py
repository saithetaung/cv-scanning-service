"""SQLite-backed durable queue for a SINGLE worker process."""
import sqlite3
import time
from contextlib import contextmanager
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

def get_batch(batch_id, owner_id):
    with connect() as db:
        b=db.execute('SELECT * FROM batches WHERE batch_id=? AND owner_id=?',(batch_id,owner_id)).fetchone()
        if not b: return None
        docs=[dict(r) for r in db.execute('SELECT document_id,filename,status,result_id,error,queued_at,started_at,finished_at FROM documents WHERE batch_id=? ORDER BY rowid',(batch_id,))]
    counts={s:sum(x['status']==s for x in docs) for s in ('QUEUED','PROCESSING','COMPLETED','FAILED')}
    final='COMPLETED' if counts['COMPLETED']==len(docs) else 'FINISHED_WITH_ERRORS' if counts['COMPLETED']+counts['FAILED']==len(docs) else 'PROCESSING' if counts['PROCESSING'] or counts['COMPLETED'] else 'QUEUED'
    now=time.time()
    terminal=final in ('COMPLETED','FINISHED_WITH_ERRORS')
    finished=[d['finished_at'] for d in docs]
    end=max(finished) if terminal and all(t is not None for t in finished) else None if terminal else now
    for doc in docs:
        doc['timing']=document_timing(doc,now)
        for column in ('queued_at','started_at','finished_at'):doc.pop(column)
    return {'batch_id':batch_id,'status':final,'total_documents':len(docs),'queued':counts['QUEUED'],'processing':counts['PROCESSING'],'completed':counts['COMPLETED'],'failed':counts['FAILED'],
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

def finish(document_id,result_id=None,error=None):
    with connect() as db:
        with db:
            now=time.time()
            db.execute('UPDATE documents SET status=?,result_id=?,error=?,updated_at=?,finished_at=? WHERE document_id=?',('FAILED' if error else 'COMPLETED',result_id,error,now,now,document_id))

def recover_interrupted():
    # Run only on startup of the exclusive CV worker, not when the API starts.
    with connect() as db:
        with db:
            now=time.time()
            db.execute("UPDATE documents SET status='QUEUED',updated_at=?,queued_at=?,started_at=NULL,finished_at=NULL WHERE status='PROCESSING'",(now,now))

def retry_document(batch_id, document_id, owner_id):
    with connect() as db:
        with db:
            r=db.execute('''SELECT d.status FROM documents d JOIN batches b ON b.batch_id=d.batch_id
                WHERE d.document_id=? AND d.batch_id=? AND b.owner_id=?''',(document_id,batch_id,owner_id)).fetchone()
            if not r:return 'NOT_FOUND'
            if r['status']!='FAILED':return 'NOT_FAILED'
            now=time.time()
            db.execute("UPDATE documents SET status='QUEUED',error=NULL,result_id=NULL,updated_at=?,queued_at=?,started_at=NULL,finished_at=NULL WHERE document_id=?",(now,now,document_id))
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
