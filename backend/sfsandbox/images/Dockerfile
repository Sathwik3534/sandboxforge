# Generic SandboxForge runner image. One image per language, built with:
#   docker build --build-arg BASE=python:3.12-slim -t sandboxforge/runner-python sfsandbox/images
ARG BASE=debian:bookworm-slim
FROM ${BASE}

# Sandbox user (code always runs as 10001 via setpriv; the account entry is only
# there so getpwuid() works for runtimes that ask).
RUN (getent group 10001 >/dev/null || groupadd -g 10001 sandbox 2>/dev/null || true) \
 && (getent passwd 10001 >/dev/null || useradd -u 10001 -g 10001 -M -d /work -s /usr/sbin/nologin sandbox 2>/dev/null || true) \
 # Defense in depth: no setuid/setgid binaries at all (NNP already neuters them)
 && find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true \
 && mkdir -p /work /sf /opt/sf \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt/*

# Plain COPY + chmod (not `COPY --chmod`) so the image also builds with the
# legacy builder, e.g. a docker CLI without the buildx plugin. Stripping CRs
# keeps the shim working when the repo was cloned on Windows with autocrlf.
COPY sfwrap.sh /opt/sf/sfwrap
RUN sed -i 's/\r$//' /opt/sf/sfwrap && chown root:root /opt/sf/sfwrap && chmod 0555 /opt/sf/sfwrap \
 # Sanity: tools the shim depends on must exist in every base image.
 && command -v setpriv && command -v timeout && command -v tar && command -v bash && command -v stat

LABEL org.opencontainers.image.title="sandboxforge-runner" \
      dev.sandboxforge.runner="1"
WORKDIR /work
ENTRYPOINT ["/opt/sf/sfwrap"]
