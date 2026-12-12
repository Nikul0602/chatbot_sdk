"""API tests for chat message submission and normalized errors."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Never
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_session_claims
from app.api.router import router
from app.api.v1 import chat as chat_module
from app.core.errors import register_exception_handlers
from app.database.session import get_session
from app.integrations.ai_provider import AIProviderError
from app.schemas.auth import SessionClaims
from app.services.auth_service import SessionInactiveError, SessionStoreUnavailable
from app.services.chat_service import ChatRequestConflict, ChatRequestInProgress
from app.services.conversation_service import ConversationNotFoundError
from app.services.rate_limit_service import RateLimitExceeded, RateLimitStoreUnavailable


class _FakeChatService:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.request_id: UUID | None = None
        self.calls: list[tuple[object, SessionClaims, UUID, str, object]] = []
        now = datetime.now(UTC)
        self.user_message = SimpleNamespace(
            id=uuid4(),
            role="user",
            content="Where is my order?",
            created_at=now,
        )
        self.assistant_message = SimpleNamespace(
            id=uuid4(),
            role="assistant",
            content="It is on the way.",
            created_at=now,
        )

    async def send_message(
        self,
        session: object,
        claims: SessionClaims,
        conversation_id: UUID,
        content: str,
        llm_service: object,
        *,
        request_id: UUID | None = None,
    ) -> tuple[object, object]:
        self.calls.append((session, claims, conversation_id, content, llm_service))
        self.request_id = request_id
        if self.error is not None:
            raise self.error
        self.user_message.content = content
        return self.user_message, self.assistant_message


@pytest.fixture
def chat_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, SessionClaims, _FakeChatService, object, object], None, None]:
    claims = SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )
    session = object()
    llm_service = object()
    service = _FakeChatService()
    monkeypatch.setattr(chat_module, "ChatService", lambda: service)

    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: session
    application.dependency_overrides[get_session_claims] = lambda: claims
    application.dependency_overrides[chat_module.get_llm_service] = lambda: llm_service

    with TestClient(application) as client:
        yield client, claims, service, session, llm_service


def test_send_message_returns_both_messages_and_uses_verified_claims(
    chat_client: tuple[TestClient, SessionClaims, _FakeChatService, object, object],
) -> None:
    client, claims, service, session, llm_service = chat_client
    conversation_id = uuid4()
    request_id = uuid4()

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "Track order 123", "request_id": str(request_id)},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "Track order 123"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == "It is on the way."
    assert service.calls == [(session, claims, conversation_id, "Track order 123", llm_service)]
    assert service.request_id == request_id


@pytest.mark.parametrize(
    "payload",
    [
        {"content": ""},
        {"content": "   "},
        {"content": "\t\r\n"},
        {"content": "x" * 4001},
        {"content": "hello", "external_user_id": "browser-selected-identity"},
        {"content": "hello", "request_id": "not-a-uuid"},
    ],
)
def test_send_message_rejects_invalid_payload_without_calling_service(
    chat_client: tuple[TestClient, SessionClaims, _FakeChatService, object, object],
    payload: dict[str, str],
) -> None:
    client, _claims, service, _session, _llm_service = chat_client

    response = client.post(f"/api/v1/conversations/{uuid4()}/messages", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert service.calls == []


def test_send_message_accepts_the_4000_character_boundary(
    chat_client: tuple[TestClient, SessionClaims, _FakeChatService, object, object],
) -> None:
    client, _claims, service, _session, _llm_service = chat_client

    response = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        json={"content": "x" * 4000},
    )

    assert response.status_code == 200
    assert len(response.json()["user_message"]["content"]) == 4000
    assert len(service.calls) == 1


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code", "expected_retry_after"),
    [
        (ConversationNotFoundError(), 404, "CONVERSATION_NOT_FOUND", None),
        (SessionInactiveError(), 401, "SESSION_INACTIVE", None),
        (SessionStoreUnavailable(), 503, "SERVER_ERROR", None),
        (RateLimitExceeded("session", 7), 429, "RATE_LIMITED", "7"),
        (RateLimitStoreUnavailable(), 503, "SERVER_ERROR", None),
        (AIProviderError("private provider detail"), 502, "AI_PROVIDER_ERROR", None),
        (ChatRequestConflict(), 409, "IDEMPOTENCY_CONFLICT", None),
        (ChatRequestInProgress(), 409, "MESSAGE_IN_PROGRESS", "1"),
    ],
)
def test_send_message_maps_service_errors_to_safe_http_responses(
    chat_client: tuple[TestClient, SessionClaims, _FakeChatService, object, object],
    error: Exception,
    expected_status: int,
    expected_code: str,
    expected_retry_after: str | None,
) -> None:
    client, _claims, service, _session, _llm_service = chat_client
    service.error = error

    response = client.post(
        f"/api/v1/conversations/{uuid4()}/messages",
        json={"content": "Track order 123"},
    )

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    assert response.headers.get("retry-after") == expected_retry_after
    assert "private provider detail" not in response.text


@pytest.mark.asyncio
async def test_llm_service_dependency_closes_the_selected_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed = False
    provider_creations = 0

    class FakeProvider:
        async def generate_response(self, *_args: object, **_kwargs: object) -> str:
            return "answer"

        async def aclose(self) -> None:
            nonlocal closed
            closed = True

    fake_provider = FakeProvider()

    def create_provider(_settings: object) -> FakeProvider:
        nonlocal provider_creations
        provider_creations += 1
        return fake_provider

    monkeypatch.setattr(chat_module, "OpenAIProvider", create_provider)
    monkeypatch.setattr(chat_module, "get_settings", lambda: object())

    dependency = chat_module.get_llm_service()
    service = await anext(dependency)
    assert service is not None
    assert provider_creations == 0

    response = await service.generate_response([{"role": "user", "content": "question"}])
    assert response == "answer"
    assert provider_creations == 1

    await dependency.aclose()

    assert closed
    assert provider_creations == 1


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (ConversationNotFoundError(), 404),
        (RateLimitExceeded("session", 7), 429),
    ],
)
def test_rejected_chat_request_does_not_load_provider_settings(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_status: int,
) -> None:
    service = _FakeChatService()
    service.error = error
    monkeypatch.setattr(chat_module, "ChatService", lambda: service)
    provider_creations = 0

    def fail_if_provider_created(_settings: object) -> Never:
        nonlocal provider_creations
        provider_creations += 1
        raise AssertionError("OpenAI provider must not be created for rejected requests.")

    monkeypatch.setattr(chat_module, "OpenAIProvider", fail_if_provider_created)

    settings_loader = chat_module.get_settings
    settings_reads = 0

    def track_settings_read():
        nonlocal settings_reads
        settings_reads += 1
        return settings_loader()

    monkeypatch.setattr(chat_module, "get_settings", track_settings_read)

    application = FastAPI()
    application.include_router(router)
    register_exception_handlers(application)
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_session_claims] = lambda: SessionClaims(
        bot_id=uuid4(),
        session_id=uuid4(),
        session_kind="anonymous",
    )

    with TestClient(application) as client:
        response = client.post(
            f"/api/v1/conversations/{uuid4()}/messages",
            json={"content": "Track order 123"},
        )

    assert response.status_code == expected_status
    assert settings_reads == 0
    assert provider_creations == 0
    assert len(service.calls) == 1
