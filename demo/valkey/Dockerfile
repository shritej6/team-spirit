FROM docker.io/valkey/valkey:9.2.2
RUN apt-get update -qq && apt-get install -y -qq python3 iptables && rm -rf /var/lib/apt/lists/*
COPY *.py /opt/valkey/
