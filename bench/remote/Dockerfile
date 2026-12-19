# Prebuilt box for rented GPUs (CI, self-fix and bench only, not an end-user image): the harness, Ollama and a warm
# package cache, so a fresh box is ready in minutes and does not depend on a cold apt/pip/uv download.
# Models are NOT baked in: `mentat.sources` installs them on the box. Built per commit by
# .github/workflows/bench-image.yml and pushed as reshdesu/mentat-bench:<sha> and :latest.
# SETUP in vast.py is idempotent: it fetches and checks out the run's commit over this clone.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PATH=/root/.local/bin:$PATH
RUN apt-get update -qq \
 && apt-get install -y -qq git python3 nodejs rsync curl zstd ca-certificates procps openssh-client >/dev/null \
 && rm -rf /var/lib/apt/lists/*
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
RUN curl -fsSL https://ollama.com/install.sh | sh
ARG COMMIT=main
RUN git clone -q https://github.com/reshdesu/mentat.git /root/mentat \
 && cd /root/mentat && git checkout -q "$COMMIT" && uv sync -q --group dev
# The task suite's regression check runs `uv run` offline in a clone of each task's base commit: warm each one.
RUN cd /root/mentat && for b in $(python3 -c "import sys; sys.path.insert(0, 'bench/selfhost'); import tasks; print(' '.join(sorted({t.get('base', tasks.BASE) for t in tasks.TASKS})))"); do \
      git worktree add -q -f --detach /root/warm-$b $b && (cd /root/warm-$b && uv sync -q --group dev); \
    done
