from unittest.mock import Mock

from botocore.exceptions import NoCredentialsError

from app.cv import textract


def test_retry_reloads_aws_login_session(monkeypatch):
    stale_client = Mock()
    stale_client.analyze_document.side_effect = NoCredentialsError()
    refreshed_client = Mock()
    refreshed_client.analyze_document.return_value = {'Blocks': []}
    session_factory = Mock(side_effect=[
        Mock(client=Mock(return_value=stale_client)),
        Mock(client=Mock(return_value=refreshed_client)),
    ])
    monkeypatch.setattr(textract.boto3, 'Session', session_factory)
    monkeypatch.setattr(textract, 'throttle', Mock())
    monkeypatch.setattr(textract.time, 'sleep', Mock())

    assert textract.analyze(b'page') == {'Blocks': []}
    assert session_factory.call_count == 2
    refreshed_client.analyze_document.assert_called_once_with(
        Document={'Bytes': b'page'}, FeatureTypes=['TABLES', 'FORMS', 'LAYOUT'],
    )
