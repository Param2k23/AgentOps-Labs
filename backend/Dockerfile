FROM python:3.12-slim AS exporter
WORKDIR /app
ENV POETRY_VIRTUALENVS_CREATE=false PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir poetry==2.4.1
COPY pyproject.toml poetry.lock ./
# Keep the locked dependency versions but use the matching CPU wheel on
# Linux x86_64. Installing the default CUDA stack can exhaust laptop storage.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install poetry-plugin-export==1.9.0 && \
    poetry export --only main -o requirements.txt && \
    if [ "$(uname -m)" = x86_64 ]; then \
      awk '/^[^ ]/ {skip = /^(torch==|cuda-|nvidia-|triton==)/} !skip' requirements.txt > cpu.txt && \
      grep -q '^torch==2\.16\.0 ' requirements.txt && \
      echo 'torch @ https://download-r2.pytorch.org/whl/cpu/torch-2.16.0%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl#sha256=3fbb45061f100b1ecc181ae0f4cae84f485569b51b59d069dff1127e2afb199e' >> cpu.txt && \
      mv cpu.txt requirements.txt || exit 1; \
    fi

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
COPY --from=exporter /app/requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-deps --require-hashes -r requirements.txt && pip check
COPY . ./
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
