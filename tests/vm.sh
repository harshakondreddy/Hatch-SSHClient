#!/bin/bash
# Runs test files in a Linux VM on the Mac. The VM is kept between runs (stopped, not deleted), so only
# the first run pays for setting it up.
#   bash tests/vm.sh ui            one file
#   bash tests/vm.sh               all of them
#   SHOW=. bash tests/vm.sh core   every line, for finding where it hangs
#   bash tests/vm.sh delete        remove the VM and get its disk space back
set -e
export PATH=/opt/homebrew/bin:$PATH
cd "$(dirname "$0")/.."
V=hatchui
[ "$1" = delete ] && exec limactl delete -f $V
files=${*:-layout new ui fixes cases core demo review every functional e2e ux combos stress}
if ! limactl list -q | grep -qx $V; then
  limactl start -y --name=$V --cpus=4 --memory=4 --disk=20 --mount-none --containerd=none template:ubuntu-24.04
  limactl shell --workdir / $V sudo bash -c '
    set -e; export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq build-essential pkg-config libssl-dev openssh-server tmux vim curl sudo python3-venv >/dev/null
    curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal >/dev/null 2>&1
    python3 -m venv /opt/venv && /opt/venv/bin/pip install -q playwright openpyxl pillow && /opt/venv/bin/playwright install --with-deps chromium >/dev/null 2>&1
    mkdir -p /run/sshd /opt/h'
else
  limactl start -y $V >/dev/null 2>&1 || true
fi
trap 'limactl stop $V >/dev/null 2>&1' EXIT
COPYFILE_DISABLE=1 tar cf - --exclude=target --exclude=gen src-tauri ui tests | limactl shell --workdir / $V sudo tar xf - -C /opt/h 2>/dev/null
limactl shell --workdir / $V sudo bash -c "mkdir -p /opt/shots && chmod 755 /opt/h && cd /opt/h/src-tauri && /root/.cargo/bin/cargo build -q --no-default-features --features dev && cd .. && \
  for t in $files; do echo \"== \$t\"; start=\$SECONDS; ONLY='$ONLY' PYTHONUNBUFFERED=1 SLOW=1 SHOTS=/opt/shots/\$t DEVSERVER=\$PWD/src-tauri/target/debug/devserver timeout ${LIMIT:-900} /opt/venv/bin/python tests/\$t.py 2>&1 | grep --line-buffered -E '${SHOW:-^FAIL|checks|Error|^   |Timeout}' | head -200; echo \"took \$((SECONDS-start)) s\"; done"
