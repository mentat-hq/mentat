#!/bin/sh
# KIND: plain (key login, sudo without password), pw (password login only, sudo asks for the password),
# ro (key login; mentat's hosts.json marks it read-only).
set -e
ssh-keygen -A >/dev/null
KIND="${KIND:-plain}"
if [ -n "$PUBKEY" ]; then echo "$PUBKEY" > /home/mentat/.ssh/authorized_keys; fi
chown -R mentat:mentat /home/mentat/.ssh; chmod 600 /home/mentat/.ssh/authorized_keys 2>/dev/null || true
echo "mentat:${PASSWORD:-sandworm}" | chpasswd 2>/dev/null
if [ "$KIND" = pw ]; then
  printf 'PasswordAuthentication yes\nKbdInteractiveAuthentication no\nPubkeyAuthentication no\n' >> /etc/ssh/sshd_config
  echo 'mentat ALL=(ALL) ALL' > /etc/sudoers.d/mentat
else
  printf 'PasswordAuthentication no\n' >> /etc/ssh/sshd_config
  echo 'mentat ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/mentat
fi
echo "AllowTcpForwarding yes" >> /etc/ssh/sshd_config
# A web service that is "down" with a reason in its log, for the gemma follow-up tasks.
echo "2026/12/18 10:00:00 [emerg] bind() to 0.0.0.0:80 failed (98: Address in use)" > /var/log/nginx/error.log
exec /usr/sbin/sshd -D -e
