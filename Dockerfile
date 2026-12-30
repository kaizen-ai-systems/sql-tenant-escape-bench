# The runner of `make verify-exploits`. It connects to the three databases of docker-compose.yml only.
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
WORKDIR /bench
COPY runner/requirements.txt runner/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r runner/requirements.txt
COPY corpus corpus
COPY db db
COPY tebench tebench
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m", "tebench", "verify-exploits"]
