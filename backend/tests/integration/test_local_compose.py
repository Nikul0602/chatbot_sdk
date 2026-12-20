"""Check the resolved local Compose configuration without starting containers."""

import json
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[3]


def compose_config(profile: str) -> dict:
    docker = shutil.which("docker")
    if not docker or subprocess.run([docker, "compose", "version"], capture_output=True).returncode:
        pytest.skip("Docker Compose is unavailable")

    result = subprocess.run(
        [
            docker,
            "compose",
            "--env-file",
            ".env.example",
            "--profile",
            profile,
            "config",
            "--format",
            "json",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return json.loads(result.stdout)


def test_demo_api_uses_internal_services_and_loopback_port() -> None:
    services = compose_config("api")["services"]
    assert set(services) == {"api", "postgres", "redis"}
    api = services["api"]
    for service, variable in (("postgres", "DATABASE_URL"), ("redis", "REDIS_URL")):
        assert api["depends_on"][service]["condition"] == "service_healthy"
        assert urlsplit(api["environment"][variable]).hostname == service

    (port,) = api["ports"]
    assert (port["host_ip"], str(port["published"]), port["target"]) == ("127.0.0.1", "8000", 8000)
    assert "/api/v1/health" in " ".join(api["healthcheck"]["test"])
    startup = " ".join(api["command"])
    assert startup.index("alembic upgrade head") < startup.index("python -m app")
    assert "--loop asyncio" in startup

    settings = next(m for m in api["volumes"] if m["target"] == "/srv/.env")
    assert settings["read_only"] is True
    assert Path(settings["source"]).resolve() == ROOT / ".env"
    assert "INSTALLATION_API_KEY" not in api["environment"]


def test_demo_profile_runs_all_services_with_only_the_host_credential() -> None:
    config = compose_config("demo")
    assert set(config["services"]) == {"demo", "api", "postgres", "redis"}
    demo = config["services"]["demo"]
    assert demo["depends_on"]["api"]["condition"] == "service_healthy"
    assert demo["environment"]["DEMO_COMPOSE"] == "1"
    assert set(demo["environment"]) <= {"DEMO_COMPOSE", "DEMO_BOT_ID"}
    assert not demo.get("volumes")
    assert not demo["build"].get("args")
    (secret,) = demo["secrets"]
    assert secret["source"] == "installation_api_key"
    assert config["secrets"][secret["source"]]["environment"] == "INSTALLATION_API_KEY"
    (port,) = demo["ports"]
    assert (port["host_ip"], str(port["published"]), port["target"]) == ("127.0.0.1", "5173", 5173)
    assert "127.0.0.1:5173" in " ".join(demo["healthcheck"]["test"])


def test_demo_container_packaging_excludes_dev_dependencies_and_sdk_symlink() -> None:
    package_json = json.loads((ROOT / "demo" / "package.json").read_text(encoding="utf-8"))
    dependencies = package_json.get("dependencies", {})
    dev_dependencies = package_json.get("devDependencies", {})

    assert "@vitejs/plugin-basic-ssl" not in dependencies
    assert "@vitejs/plugin-basic-ssl" not in dev_dependencies
    assert "vite" in dependencies
    assert "vite" not in dev_dependencies
    assert "typescript" in dev_dependencies

    package_lock = json.loads((ROOT / "demo" / "package-lock.json").read_text(encoding="utf-8"))
    root_lock_pkg = package_lock["packages"][""]
    assert root_lock_pkg.get("dependencies") == dependencies
    assert root_lock_pkg.get("devDependencies") == dev_dependencies
    assert "node_modules/@vitejs/plugin-basic-ssl" not in package_lock["packages"]

    dockerfile = (ROOT / "demo" / "Dockerfile").read_text(encoding="utf-8")
    assert "npm --prefix demo prune --omit=dev" in dockerfile
    assert "rm -rf /workspace/demo/node_modules/@chatbot-platform/sdk" in dockerfile
    assert dockerfile.index("npm --prefix demo prune --omit=dev") < dockerfile.index(
        "COPY --from=build /workspace/demo/node_modules ./node_modules"
    )
