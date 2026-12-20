"""API integration tests for operator-only knowledge management and error mapping."""

from __future__ import annotations

from datetime import UTC, datetime
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_operator_user, get_session
from app.api.router import router
from app.api.v1 import knowledge as knowledge_module
from app.core.errors import register_exception_handlers
from app.core.security import create_platform_jwt, create_session_token
from app.integrations.ai_provider import AIProviderError
from app.integrations.embedding_provider import DEFAULT_OPENAI_EMBEDDING_MODEL
from app.models.knowledge import KnowledgeDocument
from app.models.user import User


def _build_client(
    *,
    operator: User | None = None,
    embedding_provider: object | None = None,
) -> tuple[TestClient, FastAPI]:
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.dependency_overrides[get_session] = lambda: object()
    if operator is not None:
        app.dependency_overrides[get_operator_user] = lambda: operator
    if embedding_provider is not None:
        app.dependency_overrides[knowledge_module.get_embedding_provider] = lambda: (
            embedding_provider
        )
    return TestClient(app), app


def _set_min_env(monkeypatch: pytest.MonkeyPatch) -> None:
    env = {
        "DATABASE_URL": "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/chatbot",
        "REDIS_URL": "redis://127.0.0.1:6379/0",
        "OPERATOR_EMAIL": "operator@example.com",
        "INSTALLATION_API_KEY": "k" * 32,
        "JWT_SECRET": "j" * 32,
        "SESSION_TOKEN_SECRET": "s" * 32,
        "ALLOWED_ORIGINS": '["http://localhost:5173"]',
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    from app.core.config import get_settings

    get_settings.cache_clear()


@pytest.mark.parametrize("method", ["POST", "PUT"])
def test_upload_authentication_before_parsing_and_total_ceiling(monkeypatch, method):
    _set_min_env(monkeypatch)
    url = f"/api/v1/bots/{uuid4()}/knowledge/documents"
    if method == "PUT":
        url += f"/{uuid4()}"
    client, _ = _build_client()
    with monkeypatch.context() as m:
        parse = Mock(side_effect=AssertionError("multipart parsed before auth"))
        m.setattr(knowledge_module.Request, "form", parse)
        for auth in ["", "Basic invalid", "Bearer invalid"]:
            response = client.request(
                method, url, headers={"Authorization": auth}, files={"file": ("faq.txt", b"abc")}
            )
            assert response.status_code == 401
        parse.assert_not_called()

    client, app = _build_client(operator=User(id=uuid4()))
    monkeypatch.setattr(knowledge_module, "_MULTIPART_MARGIN", 256)
    monkeypatch.setattr(
        knowledge_module, "get_settings", lambda: SimpleNamespace(kb_max_document_bytes=8)
    )
    headers = {"Content-Type": "multipart/form-data; boundary=example"}
    assert (
        client.request(
            method,
            url,
            headers={**headers, "Content-Length": "-1"},
            content=b"x",
        ).status_code
        == 400
    )
    for body in (b"x" * 300, iter([b"--example\r\n", b"x" * 300])):
        response = client.request(method, url, headers=headers, content=body)
        assert response.status_code == 413
    assert client.request(method, url, files={"file": ("faq.txt", b"x" * 9)}).status_code == 413
    assert (
        client.request(
            method, url, files={"file": ("faq.txt", b"x")}, data={"metadata": "bad"}
        ).status_code
        == 422
    )
    assert "multipart/form-data" in str(app.openapi())


@pytest.mark.asyncio
async def test_lazy_provider_only_constructs_once_off_thread(monkeypatch):
    fake = SimpleNamespace(
        model_name="local", embed_texts=AsyncMock(return_value=[]), aclose=AsyncMock()
    )
    threads = []

    def create(settings):
        threads.append(get_ident())
        return fake

    monkeypatch.setattr(knowledge_module, "create_embedding_provider", create)
    provider = knowledge_module._LazyEmbeddingProvider(
        SimpleNamespace(embedding_model="local", embedding_provider="qwen3_local")
    )
    assert provider.model_name == "local"
    whitespace_provider = knowledge_module._LazyEmbeddingProvider(
        SimpleNamespace(embedding_model="   ", embedding_provider="openai")
    )
    assert whitespace_provider.model_name == DEFAULT_OPENAI_EMBEDDING_MODEL
    assert not threads
    await provider.embed_texts(["one"])
    await provider.embed_texts(["two"])
    await provider.aclose()
    assert len(threads) == 1 and threads[0] != get_ident()
    fake.aclose.assert_awaited_once()


def test_knowledge_routes_reject_sdk_tokens_installation_keys_and_non_operators(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_min_env(monkeypatch)
    bot_id = uuid4()
    non_operator = User(
        id=uuid4(),
        email="other-user@example.com",
        hashed_password="x",
        is_active=True,
    )

    class FakeSession:
        async def scalar(self, *_args: object) -> User:
            return non_operator

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.dependency_overrides[get_session] = lambda: FakeSession()
    client = TestClient(app)

    sdk_token = create_session_token(bot_id, str(uuid4()), "anonymous")
    sdk_resp = client.get(
        f"/api/v1/bots/{bot_id}/knowledge/documents",
        headers={"Authorization": f"Bearer {sdk_token}"},
    )
    assert sdk_resp.status_code == 401

    install_resp = client.get(
        f"/api/v1/bots/{bot_id}/knowledge/documents",
        headers={"Authorization": f"Bearer {'k' * 32}"},
    )
    assert install_resp.status_code == 401

    other_jwt = create_platform_jwt(non_operator.id)
    forbidden_resp = client.get(
        f"/api/v1/bots/{bot_id}/knowledge/documents",
        headers={"Authorization": f"Bearer {other_jwt}"},
    )
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.json()["error"]["code"] == "FORBIDDEN"


def test_operator_can_upload_list_replace_delete_and_reindex_knowledge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_min_env(monkeypatch)
    operator = User(
        id=uuid4(),
        email="operator@example.com",
        hashed_password="x",
        is_active=True,
    )
    bot_id = uuid4()
    doc_id = uuid4()
    now = datetime.now(UTC)
    sample_doc = KnowledgeDocument(
        id=doc_id,
        bot_id=bot_id,
        filename="faq.md",
        source_format="md",
        raw_content="# FAQ",
        content_sha256="a" * 64,
        embedding_model="fake-embed",
        document_metadata={"topic": "faq"},
        chunk_count=1,
        created_at=now,
        updated_at=now,
    )

    class FakeService:
        def __init__(self, *_args: object) -> None:
            pass

        async def list_documents(self, *_args: object, **_kwargs: object):
            return [sample_doc]

        async def create_document(self, *_args: object, **_kwargs: object):
            return sample_doc

        async def get_document(self, *_args: object, **_kwargs: object):
            return sample_doc

        async def update_document(self, *_args: object, **_kwargs: object):
            return sample_doc

        async def delete_document(self, *_args: object, **_kwargs: object) -> None:
            return None

        async def reindex_bot(self, *_args: object, **_kwargs: object):
            return {
                "bot_id": bot_id,
                "total_documents": 1,
                "reindexed_count": 1,
                "skipped_count": 0,
                "failed_count": 0,
                "results": [
                    {
                        "document_id": doc_id,
                        "filename": "faq.md",
                        "status": "reindexed",
                        "chunk_count": 1,
                        "error": None,
                    }
                ],
            }

    monkeypatch.setattr(knowledge_module, "KnowledgeService", FakeService)
    fake_provider = SimpleNamespace(embed_texts=AsyncMock(), aclose=AsyncMock())
    client, _ = _build_client(operator=operator, embedding_provider=fake_provider)

    created = client.post(
        f"/api/v1/bots/{bot_id}/knowledge/documents",
        files={"file": ("faq.md", b"# FAQ\n\nAnswer.", "text/markdown")},
        data={"metadata": '{"topic": "faq"}'},
    )
    assert created.status_code == 201
    assert created.json()["filename"] == "faq.md"
    assert created.json()["metadata"] == {"topic": "faq"}

    listed = client.get(f"/api/v1/bots/{bot_id}/knowledge/documents")
    assert listed.status_code == 200
    assert len(listed.json()["documents"]) == 1

    fetched = client.get(f"/api/v1/bots/{bot_id}/knowledge/documents/{doc_id}")
    assert fetched.status_code == 200

    replaced = client.put(
        f"/api/v1/bots/{bot_id}/knowledge/documents/{doc_id}",
        files={"file": ("faq.md", b"# FAQ\n\nUpdated.", "text/markdown")},
    )
    assert replaced.status_code == 200

    reindexed = client.post(f"/api/v1/bots/{bot_id}/knowledge/reindex")
    assert reindexed.status_code == 200
    assert reindexed.json()["reindexed_count"] == 1

    deleted = client.delete(f"/api/v1/bots/{bot_id}/knowledge/documents/{doc_id}")
    assert deleted.status_code == 204


def test_knowledge_upload_normalizes_provider_errors_to_502_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_min_env(monkeypatch)
    operator = User(
        id=uuid4(),
        email="operator@example.com",
        hashed_password="x",
        is_active=True,
    )
    bot_id = uuid4()

    class FailingService:
        def __init__(self, *_args: object) -> None:
            pass

        async def create_document(self, *_args: object, **_kwargs: object):
            raise AIProviderError("secret-provider-detail")

    monkeypatch.setattr(knowledge_module, "KnowledgeService", FailingService)
    fake_provider = SimpleNamespace(embed_texts=AsyncMock(), aclose=AsyncMock())
    client, _ = _build_client(operator=operator, embedding_provider=fake_provider)

    response = client.post(
        f"/api/v1/bots/{bot_id}/knowledge/documents",
        files={"file": ("faq.txt", b"Hello", "text/plain")},
    )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "code": "AI_PROVIDER_ERROR",
            "message": "The AI provider could not generate a response.",
        }
    }
    assert "secret-provider-detail" not in response.text
