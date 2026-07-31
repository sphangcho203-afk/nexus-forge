import json
import httpx
import pytest
from nexus.providers.openai_compatible import OpenAICompatibleProvider
from nexus.providers.gemini import GeminiProvider
from nexus.exceptions import RateLimitError
from nexus.providers.base import Message

class FakeStream:
    status_code=200; is_error=False; text=""; headers={}
    async def __aenter__(self): return self
    async def __aexit__(self,*args): return None
    async def aiter_lines(self):
        yield 'data: '+json.dumps({"choices":[{"delta":{"content":"hello"}}]})
        yield 'data: [DONE]'

class FakeClient:
    def __init__(self,*a,**k): pass
    async def __aenter__(self): return self
    async def __aexit__(self,*args): return None
    def stream(self,*a,**k): return FakeStream()

@pytest.mark.asyncio
async def test_openai_compatible_stream(monkeypatch):
    monkeypatch.setattr(httpx,"AsyncClient",FakeClient)
    p=OpenAICompatibleProvider("local","m","http://example",None)
    chunks=[c async for c in p.stream([Message("user","x")])]
    assert chunks==["hello"]


class FakeErrorStream:
    status_code = 429
    is_error = True
    headers = {}

    def __init__(self):
        self.read_called = False
        self.text = "quota exhausted"

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def aread(self):
        self.read_called = True
        return self.text.encode()

    async def aiter_lines(self):
        if False:
            yield ""


class FakeErrorClient:
    last_stream = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def stream(self, *args, **kwargs):
        self.__class__.last_stream = FakeErrorStream()
        return self.__class__.last_stream


@pytest.mark.asyncio
async def test_openai_stream_reads_error_body_before_classification(monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", FakeErrorClient)
    provider = OpenAICompatibleProvider("openai", "m", "https://example.test/v1", None)
    with pytest.raises(RateLimitError):
        [chunk async for chunk in provider.stream([Message("user", "x")])]
    assert FakeErrorClient.last_stream.read_called is True


@pytest.mark.asyncio
async def test_gemini_stream_reads_error_body_before_classification(monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", FakeErrorClient)
    provider = GeminiProvider("gemini-test", api_key="test-key")
    with pytest.raises(RateLimitError):
        [chunk async for chunk in provider.stream([Message("user", "x")])]
    assert FakeErrorClient.last_stream.read_called is True
