# An unchanged Valkey server, with Python for cluster.py and iptables to cut links.
FROM docker.io/valkey/valkey:9.2.2@sha256:4f4df4329a2987d49cc51196136f523cbba2f8bd331cca23a7d85ca058e2d28d
RUN apt-get update -qq && apt-get install -y -qq python3 iptables && rm -rf /var/lib/apt/lists/*
COPY *.py /opt/valkey/
