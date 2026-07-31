from nexus.utils.redaction import redact

def test_redacts_keys():
    out=redact("api_key=secretvalue token: abcdef")
    assert "secretvalue" not in out and "abcdef" not in out
