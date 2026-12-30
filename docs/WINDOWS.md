# Hatch on Windows

New and not yet used by hand on a real Windows PC. Windows 10 (1809) or later, x64, with the WebView2 runtime (part of Windows 11; the installer fetches it if it is missing).

## Get it

GitHub > Actions > **Windows** > the latest green run > artifact `hatch-windows-x64`. It holds `Hatch_<version>_x64-setup.exe` (installs for your user, no administrator) and `Hatch-portable/`. Neither is signed, so SmartScreen warns: **More info > Run anyway**.

## What a first install looks like

Seen on clean GitHub runners, Windows Server 2025 (x64) and Windows 11 on ARM (`tests/windows_install.py`):

1. **SmartScreen**, "Windows protected your PC", publisher unknown: **More info**, then **Run anyway**. This stays until the installer is signed, which costs money.
2. The installer: Welcome > folder (`%LOCALAPPDATA%\Hatch`) > Installing > Next > Finish, with "Run Hatch" and "Create desktop shortcut" ticked.
3. Hatch opens with an empty server list.

`Hatch-portable\Hatch.exe` starts without installing anything; keep `kubectl.exe` in the same folder.

No administrator (UAC) prompt, no firewall prompt (Hatch and its tunnels listen on 127.0.0.1 only), no Credential Manager entry, and a user who is not an administrator can install and remove it. Uninstalling keeps the saved servers unless "Delete the application data" is ticked.

Both runners already had WebView2. On a PC without it the installer downloads it, so that PC needs internet access during setup. A company PC can block unsigned programs altogether (AppLocker, WDAC, Smart App Control); "Run anyway" does not help there.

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
| `python tests/functional.py`, `e2e.py`, `ux.py`, `combos.py`, `stress.py` | Features at their edges, whole tasks, and load. See tests/README.md. Need MSYS2 with `openssh`; also run on Linux |
| `node --test tests/unit.test.mjs` | Unit tests of the window's pure parts |
| `python tests/windows_app.py <Hatch.exe>` | The installed app |
| `python tests/windows_desktop.py <Hatch.exe>` (`desktop.yml`) | The installed app on a real desktop: real keys and mouse, German and French layouts, a file dragged from Explorer, 125% and 150% text, with screenshots and a video |
| `python tests/windows_install.py <setup.exe>` (`install.yml`) | A first install from a downloaded file: every warning and installer page, the first start, uninstall, and a non-administrator user |

The Python tests need the test build (`cargo build --no-default-features --features dev`). `windows.py` and `windows_sshd.py` set the `ssh-agent` service to manual, start it and empty it, so run them on a throwaway machine.

## Still to check on a real PC

The runners have no physical keyboard, screen, sleep or company network. Not checked there:

- Your own keyboard layout and input method, trackpad and touch, a second monitor with a different scale
- Vim, less and tmux in PowerShell and on servers
- WSL 2 (WSL 1 is checked), Pageant, hardware keys, a corporate proxy
- Sleep and wake, "keep awake", VPN changes
- A real cluster with its login plugin (`kubelogin`, `aws`), a pod shell and followed logs
- A PowerShell profile with a custom prompt (Oh My Posh, Starship): following the folder and startup commands rely on the prompt
- Long lines and scrollback after making the window narrower and wider
- A PC without WebView2, and one with company application control

## Trying it by hand on a cloud Windows desktop

`.github/workflows/remote-desktop.yml` starts a Windows machine on GitHub with the latest build installed, and lets you in over your own Tailscale network. Nothing is opened to the internet.

GitHub shows the "Run workflow" button only for workflows that are on the default branch, so this works once the file is on `main`.

1. Make a free account at tailscale.com and install the Tailscale app on your iPhone.
2. In Tailscale's admin console, under Settings > Keys, create an auth key: ephemeral on, reusable off.
3. In the GitHub repository, Settings > Secrets and variables > Actions, add `TS_AUTHKEY` (that key) and `RDP_PASSWORD` (14 characters or more, with upper case, lower case, a digit and a sign). Type them there only, never in a chat or a file.
4. Actions > "Windows remote desktop (manual)" > Run workflow. Choose the branch and the minutes (60 by default).
5. In the Windows App on the iPhone, with Tailscale on, add a PC named `hatch-windows`, user `runneradmin`, and your password.
6. To end it early, make a folder named `STOP` on the desktop, or cancel the run.

A one-off auth key works once: make a new one for the next run.

