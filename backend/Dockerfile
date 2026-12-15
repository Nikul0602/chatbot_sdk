FROM python:3.12-slim AS dependencies
WORKDIR /build
COPY pyproject.toml constraints.txt ./
# Cache the runtime dependencies independently of application source changes.
RUN python -m venv /opt/venv \
    && python -c "import tomllib; print(*tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies'], sep='\n')" > requirements.txt \
    && /opt/venv/bin/python -m pip install --no-cache-dir -c constraints.txt -r requirements.txt

FROM python:3.12-slim
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY --from=dependencies /opt/venv /opt/venv
COPY alembic.ini ./
COPY app ./app
USER 10001:10001
CMD ["python", "-m", "app", "--host", "0.0.0.0", "--port", "8000", "--loop", "asyncio"]
