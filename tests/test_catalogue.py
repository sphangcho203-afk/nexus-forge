import pytest

from nexus.auth.store import CredentialStore
from nexus.config.models import NexusConfig
from nexus.providers.catalogue import ModelCatalogue


@pytest.mark.asyncio
async def test_mock_catalogue(tmp_path):
    catalogue = ModelCatalogue(NexusConfig(), CredentialStore(tmp_path / "auth.json"))
    models = await catalogue.list("mock")
    assert models[0].id == "nexus-mock"
