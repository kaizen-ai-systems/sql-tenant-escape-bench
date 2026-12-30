# The runner of `make verify-exploits`. It connects to the three databases of docker-compose.yml only.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /bench
COPY runner/requirements.txt runner/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r runner/requirements.txt
COPY corpus corpus
COPY db db
COPY tebench tebench
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m", "tebench", "verify-exploits"]
