from fastapi.testclient import TestClient
import fitz


def test_single_upload_and_result_without_auth(tmp_path, monkeypatch):
    from app.cv import jobs, service, storage, worker
    from app.cv.api import app
    from app.cv.config import settings

    monkeypatch.setattr(settings, 'data_dir', tmp_path)
    monkeypatch.setattr(service, 'analyze', lambda image: {
        'Blocks': [
            {'BlockType': 'LINE', 'Text': 'Full name: Test Seafarer'},
            {'BlockType': 'LINE', 'Text': 'Religion: Buddhist'},
            {'BlockType': 'LINE', 'Text': 'No of children: 2.0'},
            {'BlockType': 'LINE', 'Text': 'YEAR: 2018–19 (Final)'},
        ]
    })
    with fitz.open() as doc:
        doc.new_page()
        content = doc.tobytes()

    with TestClient(app) as client:
        assert client.get('/health').status_code == 200
        response = client.post(
            '/api/v1/cv/batches',
            files={'files': ('cv1.pdf', content, 'application/pdf')},
        )
        assert response.status_code == 202, response.text
        batch_id = response.json()['batch_id']
        status_url = f'/api/v1/cv/batches/{batch_id}'
        status = client.get(status_url)
        assert status.status_code == 200
        assert status.json()['queued'] == 1

        job = jobs.claim()
        assert job is not None
        worker.execute(job)

        status = client.get(status_url).json()
        assert status['status'] == 'COMPLETED'
        result_id = status['documents'][0]['result_id']
        result = client.get(f'/api/v1/cv/results/{result_id}')
        assert result.status_code == 200
        assert result.json()['extractedData']['crewName'] == 'Test Seafarer'
        assert result.json()['extractedData']['religion'] == 'Buddhism'
        assert result.json()['extractedData']['academicYear'] == '2018–19 (Final)'
        document_id = status['documents'][0]['document_id']
        saved = storage.load_json(batch_id, document_id)
        assert saved['extractedData']['noOfChild'] == '2'
        saved['extractedData']['noOfChild'] = 2.0
        storage.save_json(batch_id, document_id, saved)
        assert client.get(f'/api/v1/cv/results/{result_id}').json()['extractedData']['noOfChild'] == '2'
        saved['extractedData']['noOfChild'] = '*'
        saved['extractedData']['religion'] = 'chrriistan'
        saved['extractedData']['qualifications'] = [{'qualificationName': 'SSA'}]
        saved['extractedData']['rank'] = 'Chief Officer (CO)'
        saved['extractedData']['experience'] = [
            {'rankPosition': 'Bar Waiter'}, {'rankPosition': 'Radio Officer (RO)'},
        ]
        storage.save_json(batch_id, document_id, saved)
        legacy = client.get(f'/api/v1/cv/results/{result_id}').json()['extractedData']
        assert legacy['noOfChild'] is None
        assert legacy['religion'] == 'Christianity'
        assert legacy['qualifications'][0]['qualificationName'] == 'Ship Security Awareness'
        assert legacy['rank'] == 'CHIEF_OFFICER'
        assert [row['rankPosition'] for row in legacy['experience']] == ['BAR_WAITER', 'OTHER']


def test_batch_history_and_document_error_codes(tmp_path, monkeypatch):
    from botocore.exceptions import ClientError
    from app.cv import jobs, worker
    from app.cv.api import app
    from app.cv.config import settings

    monkeypatch.setattr(settings, 'data_dir', tmp_path)
    def throttle_job(*_args):
        raise ClientError({'Error': {'Code': 'ThrottlingException'}}, 'AnalyzeDocument')
    monkeypatch.setattr(worker, 'process', throttle_job)

    with TestClient(app) as client:
        with jobs.connect() as db, db:
            db.executemany('INSERT INTO batches VALUES (?, ?, ?)', [
                ('a', 'local', 100), ('b', 'local', 100), ('c', 'other', 100),
                ('older', 'local', 99), ('oldest', 'local', 98),
            ])
            db.executemany('INSERT INTO documents(document_id,batch_id,filename,status,updated_at,error) VALUES (?,?,?,?,200,?)', [
                ('failed', 'a', 'legacy.pdf', 'FAILED', 'NoCredentialsError: Processing failed'),
                ('queued', 'b', 'test.pdf', 'QUEUED', None),
                ('hidden', 'c', 'hidden.pdf', 'QUEUED', None),
                ('older-doc', 'older', 'older.pdf', 'COMPLETED', None),
                ('oldest-doc', 'oldest', 'oldest.pdf', 'COMPLETED', None),
            ])
        worker.execute(jobs.claim())

        history = client.get('/api/v1/cv/batches', params={'limit': 100}).json()
        assert [batch['batch_id'] for batch in history['batches']] == ['b', 'a', 'older']
        assert history['batches'][0] == {
            'batch_id': 'b', 'status': 'FINISHED_WITH_ERRORS', 'total_documents': 1,
            'created_at': '1970-01-01T00:01:40+00:00', 'queued': 0,
            'processing': 0, 'completed': 0, 'failed': 1,
        }
        assert history['next_cursor'] is None
        assert client.get('/api/v1/cv/batches/oldest').status_code == 200

        failed = client.get('/api/v1/cv/batches/b').json()['documents'][0]
        assert failed['error_code'] == 'OCR_TEMPORARILY_UNAVAILABLE'
        assert failed['retryable'] is True
        legacy = client.get('/api/v1/cv/batches/a').json()['documents'][0]
        assert legacy['error_code'] == 'AWS_CREDENTIALS_UNAVAILABLE'
        retry_url = '/api/v1/cv/batches/b/documents/queued/retry'
        assert client.post(retry_url).json()['status'] == 'QUEUED'
        assert client.get('/api/v1/cv/batches/b').json()['documents'][0]['error_code'] is None
        assert client.post(retry_url).json()['error_code'] == 'DOCUMENT_NOT_FAILED'
        assert client.get('/api/v1/cv/batches/missing').json()['error_code'] == 'BATCH_NOT_FOUND'
        assert client.post('/api/v1/cv/batches').json()['error_code'] == 'INVALID_REQUEST'
