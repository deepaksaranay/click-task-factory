# Reproducible runner for the task factory itself.
#   docker build -t click-task-factory .
#   docker run --rm -v "$PWD/out:/work/out" click-task-factory
# By default it replays the recorded model outputs (no API key needed).
# For live generation, pass -e ANTHROPIC_API_KEY=... and --backend anthropic.
FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates bash \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
COPY . /work

ENTRYPOINT ["python", "-m", "taskfactory", "run"]
CMD ["--backend", "replay", "--out", "/work/out/tasks"]
