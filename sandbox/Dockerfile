# Isolated Sandbox Container for executing generated user projects
FROM node:22-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv git curl bash ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3 /usr/bin/python

RUN useradd -m -s /bin/bash sandbox && mkdir -p /workspace && chown -R sandbox:sandbox /workspace
USER sandbox
WORKDIR /workspace
CMD ["sleep", "infinity"]
