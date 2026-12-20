"""Opt-in HTTP acceptance runner; see docs/guides/phase-1-to-4-live-tests.md.

Run only against a disposable database and a dedicated empty Redis instance.
The server replaces AI provider boundaries; all application services stay real.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

BOT = "00000000-0000-0000-0000-000000000002"
OTHER_BOT = "00000000-0000-0000-0000-000000000003"
OPERATOR = "00000000-0000-0000-0000-000000000001"
EMAIL = "live-test@example.com"
PASSWORD = "live-test-password-only"
INSTALLATION_KEY = "live-test-installation-key-0000000000000000"
SESSION_SECRET = "live-test-session-secret-00000000000000000"


def guard() -> None:
    from sqlalchemy.engine import make_url

    if os.environ.get("CHATBOT_LIVE_TESTS") != "1":
        raise RuntimeError("Set CHATBOT_LIVE_TESTS=1 explicitly.")
    database = make_url(os.environ["DATABASE_URL"]).database or ""
    if not database.startswith("chatbot_live_test_"):
        raise RuntimeError("A disposable chatbot_live_test_ database is required.")
    if "sdk-live-test-redis" not in os.environ["REDIS_URL"]:
        raise RuntimeError("Use the dedicated sdk-live-test-redis container.")


class FakeEmbeddings:
    model_name = "live-test-1024"

    async def embed_texts(
        self, texts: Sequence[str], *, task_type: str = "document"
    ) -> list[list[float]]:
        from app.integrations.ai_provider import AIProviderError

        if any("embedding-failure" in text for text in texts):
            raise AIProviderError("fake-provider-private-detail")
        return [([0.0, 1.0] if "no-match" in text else [1.0, 0.0]) + [0.0] * 1022 for text in texts]

    async def aclose(self) -> None:
        pass


class FakeLLM:
    async def generate_response(self, messages: list, system_prompt: str | None = None) -> str:
        from app.integrations.ai_provider import AIProviderError

        if messages[-1]["content"] == "llm-failure":
            raise AIProviderError("fake-provider-private-detail")
        prompt = system_prompt or ""
        return json.dumps(
            {
                "bot_a": "ALPHA_ONLY" in prompt,
                "bot_b": "BETA_ONLY" in prompt,
                "no_match": "No relevant knowledge context was retrieved." in prompt,
                "grounding": "untrusted" in prompt and "instead of inventing facts" in prompt,
                "history_count": len(messages),
            }
        )

    async def aclose(self) -> None:
        pass


def serve() -> None:
    # The acceptance runner exercises retrieval and its own provider doubles.
    os.environ["DEMO_REPLIES"] = "false"

    import uvicorn

    from app.api.v1 import chat, knowledge
    from app.main import create_app
    from app.services import knowledge_service
    from app.services.llm_service import LLMService

    async def llm():
        service = LLMService(FakeLLM())
        try:
            yield service
        finally:
            await service.aclose()

    knowledge.create_embedding_provider = lambda _settings: FakeEmbeddings()
    knowledge_service.create_embedding_provider = lambda _settings: FakeEmbeddings()
    app = create_app()
    app.dependency_overrides[chat.get_llm_service] = llm
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=18080,
        loop="app.main:create_event_loop",
        access_log=False,
        log_level="warning",
    )


def check() -> None:
    import httpx
    import psycopg
    import redis
    from sqlalchemy.engine import make_url

    from app.core.security import decode_session_token

    url = make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql")
    db = psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)
    store = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    client = httpx.Client(base_url="http://127.0.0.1:18080/api/v1", timeout=20)
    groups: list[str] = []

    def passed(name: str) -> None:
        groups.append(name)
        print(f"PASS {name}", flush=True)

    def sql(query: str, args: tuple = ()):
        return db.execute(query, args).fetchone()[0]

    def request(method: str, path: str, token: str | None = None, expected: int = 200, **kw):
        headers = kw.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = client.request(method, path, headers=headers, **kw)
        assert response.status_code == expected, (
            method,
            path,
            response.status_code,
            response.text[:200],
        )
        assert response.headers.get("x-request-id")
        return response

    def issue(bot: str = BOT, actor: str | None = None, conversation: str | None = None):
        payload = {"bot_id": bot}
        if actor:
            payload["external_user_id"] = actor
        if conversation:
            payload["conversation_id"] = conversation
        return request("POST", "/auth/session_token", INSTALLATION_KEY, json=payload).json()[
            "session_token"
        ]

    def conversation(token: str):
        return request("POST", "/conversations", token, expected=201, json={}).json()[
            "conversation_id"
        ]

    def send(token: str, conv: str, content: str, expected: int = 200):
        return request(
            "POST",
            f"/conversations/{conv}/messages",
            token,
            expected=expected,
            json={"content": content},
        )

    try:

        async def bootstrap_again():
            from app.database.session import get_engine
            from app.services.startup_service import startup_service

            try:
                await startup_service()
                await startup_service()
            finally:
                await get_engine().dispose()

        asyncio.run(bootstrap_again())
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        alembic_config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        expected_head = ScriptDirectory.from_config(alembic_config).get_current_head()
        assert expected_head is not None
        assert sql("SELECT version_num FROM alembic_version") == expected_head
        assert sql("SELECT extversion FROM pg_extension WHERE extname='vector'")
        public_tables = {
            row[0]
            for row in db.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'"
            ).fetchall()
        }
        assert public_tables == {
            "alembic_version",
            "users",
            "bots",
            "conversations",
            "messages",
            "chat_requests",
            "knowledge_documents",
            "knowledge_chunks",
        }
        assert (
            sql(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_name='knowledge_documents' AND column_name='embedding_fingerprint'"
            )
            == 1
        )
        assert (
            sql(
                "SELECT count(*) FROM pg_indexes WHERE indexname="
                "'ix_knowledge_chunks_embedding_hnsw'"
            )
            == 1
        )
        assert sql("SELECT count(*) FROM users") == 1
        assert sql("SELECT count(*) FROM bots") == 1
        assert store.ping()
        passed("migrations, pgvector HNSW, operator/default-bot bootstrap, Redis")

        health = request("GET", "/health", headers={"Origin": "http://localhost:3000"})
        assert health.json() == {"status": "ok"}
        assert health.headers["access-control-allow-origin"] == "http://localhost:3000"
        request(
            "POST", "/auth/login", expected=401, json={"email": EMAIL, "password": "wrong-password"}
        )
        operator = request(
            "POST", "/auth/login", json={"email": EMAIL, "password": PASSWORD}
        ).json()["access_token"]
        request("POST", "/auth/session_token", expected=401, json={"bot_id": BOT})
        request("POST", "/auth/session_token", "invalid-key", expected=401, json={"bot_id": BOT})
        passed("HTTP health, CORS, request IDs, login and installation authorization")

        db.execute(
            "INSERT INTO bots(id,owner_id,name,system_prompt,model) VALUES(%s,%s,%s,%s,%s)",
            (OTHER_BOT, OPERATOR, "Isolation test", "Other bot", "test"),
        )
        anon = issue()
        conv = conversation(anon)
        other_actor = issue(actor="other-actor")
        other_bot = issue(bot=OTHER_BOT)
        request("GET", f"/conversations/{conv}/messages", other_actor, expected=404)
        request("GET", f"/conversations/{conv}/messages", other_bot, expected=404)
        request("GET", f"/bots/{BOT}/knowledge/documents", anon, expected=401)
        request("GET", f"/bots/{BOT}/knowledge/documents", INSTALLATION_KEY, expected=401)
        passed("conversation actor/bot isolation and operator-only knowledge access")

        docs = []
        for bot, marker in [(BOT, "ALPHA_ONLY"), (OTHER_BOT, "BETA_ONLY")]:
            document = request(
                "POST",
                f"/bots/{bot}/knowledge/documents",
                operator,
                expected=201,
                files={
                    "file": ("guide.md", f"# Guide\n{marker} is the reference.", "text/markdown")
                },
                data={"metadata": '{"source":"live-acceptance"}'},
            ).json()
            docs.append(document["id"])
            assert document["chunk_count"] > 0
        reply = send(anon, conv, "What does the guide say?").json()
        result = json.loads(reply["assistant_message"]["content"])
        assert result["bot_a"] and not result["bot_b"] and result["grounding"]
        assert sql("SELECT count(*) FROM messages WHERE conversation_id=%s", (conv,)) == 2
        history = request("GET", f"/conversations/{conv}/messages", anon).json()
        assert len(history) == 2
        other_conv = conversation(other_bot)
        other_reply = send(other_bot, other_conv, "guide").json()
        result = json.loads(other_reply["assistant_message"]["content"])
        assert result["bot_b"] and not result["bot_a"]
        passed("knowledge upload, real pgvector retrieval, cross-bot isolation and persisted chat")

        result = json.loads(send(anon, conv, "no-match").json()["assistant_message"]["content"])
        assert result["no_match"] and not result["bot_a"] and result["history_count"] == 3
        for failure in ["embedding-failure", "llm-failure"]:
            response = send(anon, conv, failure, expected=502)
            assert response.json()["error"]["code"] == "AI_PROVIDER_ERROR"
            assert "fake-provider-private-detail" not in response.text
        passed("history, no-match grounding and sanitized embedding/LLM failures")

        before = sql("SELECT count(*) FROM messages WHERE conversation_id=%s", (conv,))
        for content in [" ", "x" * 4001]:
            send(anon, conv, content, expected=422)
        # Exactly 64 KiB reaches schema validation; one byte over is rejected by middleware.
        body = json.dumps({"content": "x"}, separators=(",", ":")).encode()
        for size, expected in [(65536, 200), (65537, 413)]:
            response = request(
                "POST",
                f"/conversations/{conv}/messages",
                anon,
                expected=expected,
                content=body + b" " * (size - len(body)),
                headers={"Content-Type": "application/json", "Origin": "http://localhost:3000"},
            )
            assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert sql("SELECT count(*) FROM messages WHERE conversation_id=%s", (conv,)) == before + 2
        send(anon, conv, "\U0001f642" * 4000)
        passed("blank/4001 rejection, 4000 Unicode characters, exact 64 KiB boundary and CORS")

        old_hash = sql("SELECT content_sha256 FROM knowledge_documents WHERE id=%s", (docs[0],))
        request(
            "PUT",
            f"/bots/{BOT}/knowledge/documents/{docs[0]}",
            operator,
            expected=502,
            files={"file": ("guide.md", "embedding-failure", "text/markdown")},
        )
        assert (
            sql("SELECT content_sha256 FROM knowledge_documents WHERE id=%s", (docs[0],))
            == old_hash
        )
        document = request(
            "PUT",
            f"/bots/{BOT}/knowledge/documents/{docs[0]}",
            operator,
            files={"file": ("guide.md", "# Updated\nALPHA_ONLY updated.", "text/markdown")},
        ).json()
        assert document["content_sha256"] != old_hash
        reindex = request("POST", f"/bots/{BOT}/knowledge/reindex", operator).json()
        assert reindex["reindexed_count"] == 1 and reindex["failed_count"] == 0
        request(
            "DELETE", f"/bots/{OTHER_BOT}/knowledge/documents/{docs[1]}", operator, expected=204
        )
        assert sql("SELECT count(*) FROM knowledge_chunks WHERE document_id=%s", (docs[1],)) == 0
        passed("knowledge update failure preservation, replacement, reindex and cascading delete")

        refreshed = request("POST", "/auth/session_token/refresh", anon).json()["session_token"]
        assert (
            decode_session_token(refreshed)["session_id"]
            == decode_session_token(anon)["session_id"]
        )
        auth = issue(actor="returning-user")
        auth_conv = conversation(auth)
        send(auth, auth_conv, "remember this")
        request("DELETE", "/auth/session", auth, expected=204)
        request("GET", f"/conversations/{auth_conv}/messages", auth, expected=401)
        resumed = issue(actor="returning-user", conversation=auth_conv)
        assert len(request("GET", f"/conversations/{auth_conv}/messages", resumed).json()) == 2
        request(
            "POST",
            "/auth/session_token",
            INSTALLATION_KEY,
            expected=404,
            json={"bot_id": BOT, "external_user_id": "intruder", "conversation_id": auth_conv},
        )
        platform = request("POST", "/auth/session_token", operator, json={"bot_id": BOT}).json()[
            "session_token"
        ]
        conversation(platform)
        passed("refresh scope, authenticated resumption, actor rejection and platform sessions")

        request("DELETE", "/auth/session", anon, expected=204)
        request("DELETE", "/auth/session", anon, expected=204)
        request("GET", f"/conversations/{conv}/messages", anon, expected=401)
        assert sql("SELECT count(*) FROM conversations WHERE id=%s", (conv,)) == 0
        assert sql("SELECT count(*) FROM messages WHERE conversation_id=%s", (conv,)) == 0
        abandoned = issue()
        abandoned_conv = conversation(abandoned)
        send(abandoned, abandoned_conv, "temporary")
        claims = decode_session_token(abandoned)
        store.delete(f"chatbot:anonymous-session:{BOT}:{claims['session_id']}")
        store.zadd(
            "chatbot:anonymous-session-expiries",
            {
                f"{BOT}:{claims['session_id']}": datetime.now(UTC).timestamp() - 1,
            },
        )

        async def cleanup():
            from app.database.session import get_engine, get_session_factory
            from app.integrations.redis_client import close_redis_client
            from app.services.auth_service import cleanup_expired_anonymous_sessions

            try:
                async with get_session_factory()() as session:
                    assert await cleanup_expired_anonymous_sessions(session) >= 1
            finally:
                await close_redis_client()
                await get_engine().dispose()

        asyncio.run(cleanup())
        assert sql("SELECT count(*) FROM conversations WHERE id=%s", (abandoned_conv,)) == 0
        assert sql("SELECT count(*) FROM messages WHERE conversation_id=%s", (abandoned_conv,)) == 0
        passed("idempotent anonymous end and expired-session database cleanup")

        limited = issue()
        limited_conv = conversation(limited)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(
                pool.map(
                    lambda _: client.get(
                        f"/conversations/{limited_conv}/messages",
                        headers={"Authorization": f"Bearer {limited}"},
                    ),
                    range(34),
                )
            )
        assert sum(r.status_code == 200 for r in results) == 29
        rejected = [r for r in results if r.status_code == 429]
        assert len(rejected) == 5 and all(int(r.headers["retry-after"]) >= 1 for r in rejected)
        cap_key = f"chatbot:rate-limit:installation:{datetime.now(UTC):%Y%m%d}"
        prior, ttl = store.get(cap_key), store.ttl(cap_key)
        try:
            store.set(cap_key, "1000", ex=max(ttl, 1))
            response = request("POST", "/conversations", issue(), expected=429, json={})
            assert response.json()["error"]["code"] == "RATE_LIMITED"
        finally:
            store.set(cap_key, prior, ex=max(ttl, 1))
        passed("atomic concurrent per-session limits, Retry-After and shared installation cap")
        print(f"PASS all {len(groups)} backend live acceptance groups", flush=True)
    finally:
        client.close()
        store.close()
        db.close()


if __name__ == "__main__":
    guard()
    if sys.argv[1:] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        raise SystemExit("Usage: phase_1_to_4.py serve|check")
