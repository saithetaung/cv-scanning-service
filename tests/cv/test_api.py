from fastapi.testclient import TestClient
import fitz


def test_single_upload_and_result_without_auth(tmp_path, monkeypatch):
    from app.cv import jobs, service, worker
    from app.cv.api import app
    from app.cv.config import settings

    monkeypatch.setattr(settings, 'data_dir', tmp_path)
    monkeypatch.setattr(service, 'analyze', lambda image: {
        'Blocks': [{'BlockType': 'LINE', 'Text': 'Full name: Test Seafarer'}]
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
