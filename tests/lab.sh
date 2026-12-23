#!/bin/bash
# Makes a small Rocky Linux server inside this Mac for testing SSHClient. Safe to run again.
# Remove it with: limactl delete --force lab
set -eo pipefail
LOG="$(cd "$(dirname "$0")/.." && pwd)/lab.log"; : > "$LOG"
say() { echo "$1" | tee -a "$LOG"; }
trap 'say "FAILED. The details are above and in lab.log."' ERR
export PATH="/opt/homebrew/bin:$PATH" HOMEBREW_NO_AUTO_UPDATE=1
say "1/3 Lima, the program that runs the server"
command -v limactl >/dev/null || brew install lima 2>&1 | tee -a "$LOG"
say "$(limactl --version)"
say "2/3 Rocky Linux 9 (downloads about 1 GB the first time)"
if limactl list -q 2>/dev/null | grep -qx lab; then limactl start -y lab 2>&1 | tee -a "$LOG"
else limactl start -y --name=lab --cpus=2 --memory=2 --disk=15 --mount-none --containerd=none --ssh-port=2222 template:rocky-9 2>&1 | tee -a "$LOG"; fi
say "3/3 Two test users"
limactl shell --workdir / lab sudo bash -c '
set -e
id harsha >/dev/null 2>&1 || useradd -m harsha; usermod -aG wheel harsha
id ops >/dev/null 2>&1 || useradd -m ops
echo "harsha:lab123" | chpasswd; echo "ops:lab123" | chpasswd
echo "ops ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ops; chmod 440 /etc/sudoers.d/ops; visudo -cq
echo "PasswordAuthentication yes" > /etc/ssh/sshd_config.d/01-lab.conf
command -v vim >/dev/null || dnf -y -q install vim-enhanced
sshd -t; systemctl restart sshd; cat /etc/redhat-release' 2>&1 | tee -a "$LOG"
say "LAB READY. Address 127.0.0.1, port 2222, users harsha and ops, password lab123."
