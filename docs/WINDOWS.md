# Hatch on Windows

New and not yet used by hand on a real Windows PC. Windows 10 (1809) or later, x64, with the WebView2 runtime (part of Windows 11; the installer fetches it if it is missing).

## Get it

GitHub > Actions > **Windows** > the latest green run > artifact `hatch-windows-x64`. It holds `Hatch_<version>_x64-setup.exe` (installs for your user, no administrator) and `Hatch-portable/`. Neither is signed, so SmartScreen warns: **More info > Run anyway**.

## What differs from the Mac

| | On Windows |
| --- | --- |
| Local terminal | PowerShell 7 if installed, else Windows PowerShell |
| Shortcuts | Ctrl+Shift instead of ⌘ (Settings > Shortcuts). Ctrl+letter goes to the shell |
| Window | Windows' own title bar. No menu bar, no glass |
| ssh-agent | Windows' OpenSSH agent (`\\.\pipe\openssh-ssh-agent`), or a pipe named in `SSH_AUTH_SOCK`. Pageant is not used |
| Saved data | `%APPDATA%\SSHClient\hosts.xlsx`. Passwords in it are plain text, protected only by your Windows account |
| Local paths | Shown as `/C:/Users/you`; `/` lists the drives |
| New SSH keys | Made by Hatch itself, in OpenSSH's format |
| Pasted kubeconfig | Written to a private file while `kubectl` runs, then removed (the Mac passes it without a file) |
| Updates | No Updates page: download a newer build |

Characters Windows does not allow in file names (`: * ? " < > | \`) become `_` in downloads. A copy between two servers passes through this PC, so it refuses such a name at the top level and renames it inside folders.

## Build it

With Rust (MSVC) and Node installed, in the repository:

    set AWS_LC_SYS_PREBUILT_NASM=1
    npx @tauri-apps/cli@2 build

`.github/workflows/windows.yml` also puts `kubectl.exe` inside the app.

## Tests

`.github/workflows/windows.yml` runs all of these on every push:

| Test | What it covers |
| --- | --- |
| `cargo test --no-default-features --features dev` (in `src-tauri`) | The Rust core |
| `python tests/windows.py` | The window and core against PowerShell (7, and 5.1 with `PS51=1`), local files, keys, the clipboard, and an SSH server inside the test |
| `python tests/windows_sshd.py` | Against real OpenSSH servers: keys, SFTP, SCP, jump hosts, tunnels, SOCKS, agent forwarding, run on many, telnet, session logs, `~/.ssh/config`, a lost connection. Needs MSYS2 with `openssh`. Also runs on Linux |
| `python tests/windows_every.py` | Presses the controls on every screen and fails on a script error or an unnamed control |
| `python tests/functional.py`, `e2e.py`, `ux.py`, `stress.py` | Features at their edges, whole tasks, and load. See tests/README.md. Need MSYS2 with `openssh`; also run on Linux |
| `node --test tests/unit.test.mjs` | Unit tests of the window's pure parts |
| `python tests/windows_app.py <Hatch.exe>` | The installed app |

The Python tests need the test build (`cargo build --no-default-features --features dev`). `windows.py` and `windows_sshd.py` set the `ssh-agent` service to manual, start it and empty it, so run them on a throwaway machine.

## Still to check on a real PC

- Installing and SmartScreen; how it looks at 125% and 150% scaling
- Dropping files from Explorer onto the Files panel and onto a terminal
- Real keyboard use: non-US layouts, AltGr, Ctrl+C / Ctrl+V habits, Vim
- Vim, less and tmux in PowerShell and on servers, and resizing the window
- WSL, Pageant, hardware keys, a corporate proxy
- Sleep and wake, "keep awake", VPN changes
- A real cluster with its login plugin (`kubelogin`, `aws`), a pod shell and followed logs
- A PowerShell profile with a custom prompt (Oh My Posh, Starship): following the folder and startup commands rely on the prompt
- Long lines and scrollback after making the window narrower and wider
