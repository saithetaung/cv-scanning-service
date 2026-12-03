from app.cv import jobs
from app.cv.config import settings


def test_two_document_timings_and_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'data_dir', tmp_path)
    clock = [100.0]
    monkeypatch.setattr(jobs.time, 'time', lambda: clock[0])
    jobs.init()
    jobs.init()  # Existing databases can be initialized again.
    jobs.create_batch('batch', 'local', [('first', 'a.pdf'), ('second', 'b.pdf')])
    clock[0] = 102.0
    first = jobs.claim()
    clock[0] = 103.0
    second = jobs.claim()
    clock[0] = 110.0
    jobs.finish(first['document_id'], result_id=first['document_id'])
    clock[0] = 115.0
    jobs.finish(second['document_id'], error='Failed')
    clock[0] = 150.0
    batch = jobs.get_batch('batch', 'local')
    assert batch['elapsed_seconds'] == 15.0  # Wall time, not sum of overlapping jobs.
    assert batch['documents'][0]['timing'] == {
        'queue_wait_seconds': 2.0, 'processing_seconds': 8.0, 'total_seconds': 10.0,
    }
    assert batch['documents'][1]['timing']['processing_seconds'] == 12.0
    jobs.retry_document('batch', second['document_id'], 'local')
    clock[0] = 151.0
    retried = jobs.get_batch('batch', 'local')['documents'][1]['timing']
    assert retried == {
        'queue_wait_seconds': 1.0, 'processing_seconds': None, 'total_seconds': 1.0,
    }
