# Throwaway SSH test host for mentat's SSH module tests (tests/test_ssh_live.py). Never a real machine.
FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      openssh-server sudo tmux >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m -s /bin/bash mentat \
 && mkdir -p /home/mentat/.ssh /run/sshd /var/log/nginx && chmod 700 /home/mentat/.ssh
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 22
ENTRYPOINT ["/entrypoint.sh"]
