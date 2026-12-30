# Mac and Windows parity

What Hatch is meant to do, and what proves it on each side. Built from this repository's own documents and the list of requests carried over from earlier work.

**Win** means the check also runs on Windows. **Linux** means it runs only on Linux, against the same window and core code (mostly because it needs root and real Linux users, which the Windows test server cannot give). The Mac itself is only built and unit-tested by CI: nothing here was tried by hand on a Mac.

"desktop" is `tests/windows_desktop.py`, which drives the installed app on a GitHub Windows machine; some of its pictures are in [windows-gallery/](windows-gallery/README.md).

| Feature | Proof | Where |
| --- | --- | --- |
| Log in as a user, then `sudo su`, with or without a password; a fake prompt gets nothing | `core.py`, `cases.py` R3 to R10, `ui.py` "files switch to root and follow" | Linux |
| SFTP and files as root | `ui.py`, `cases.py` R8, R10 | Linux |
| Jump hosts (one or more) | `e2e.py` "a server behind a jump host, set in the form, connects", `cases.py` L6 | Win, Linux |
| Local, remote and SOCKS tunnels | `ui.py`, `windows.py`, `windows_sshd.py`, desktop run | Win |
| Proxies, certificates, agent forwarding | `windows_sshd.py`, `windows.py` "the agent is forwarded", `cases.py` L1 | Win (certificate: Linux) |
| Import `~/.ssh/config` | `windows.py` "read with Windows' ssh" | Win |
| Hosts in a local `hosts.xlsx`, no cloud | `functional.py` "a server typed into the spreadsheet appears", `cases.py` D3 | Win, Linux |
| Saved logins; key as a file or pasted text; several startup commands | `cases.py` A1 to A4, `functional.py` | Win, Linux |
| Jump host switch in the server form | `e2e.py` | Win |
| Compact top bar; figures (CPU, memory, disk, network) | `new.py`, `ux.py` "no broken figures", `layout.py` | Win, Linux |
| Server list on hover; grid or list | `layout.py` "hover", `layout.py` every screen | Linux |
| File side bar: opens from the toolbar, follows the folder, edit, upload, download, drag and drop, right-click | desktop run (real drag from Explorer), `functional.py`, `ui.py` | Win |
| SFTP screen: this computer left, a server picked right, no automatic login | `new.py`, desktop run | Win |
| No welcome lines, terminal size text or Become root button | `ui.py`; PowerShell starts with `-NoLogo` | Win |
| Double-click connects; Settings is its own panel | `e2e.py`, desktop run | Win |
| Free splits, drag panes and tabs; type in all as one switch | `layout.py`, `e2e.py`, `cases.py` N6, `unit.test.mjs` | Win, Linux |
| Colored output and your own highlight words, any capitals | `cases.py` C7, C8, `unit.test.mjs` | Win, Linux |
| Color schemes, fonts, size | `cases.py` C3, S3, desktop run | Win, Linux |
| Vim, less, tmux, scrolling | `ui.py` Vim checks, `cases.py` T7 | Linux |
| Reconnect; tabs; sleeping tabs after 5 minutes (not with Vim open) | `new.py`, `six.py`, `u6.py` | Linux |
| Snippets, run on many, session logs, command palette | `e2e.py`, `windows_sshd.py`, `ux.py`, desktop run | Win |
| 5,000 lines of history | `scrollback: 5000` in `ui/app.js`, `cases.py` T8, T12 | Linux |
| Keys x jump host x startup commands; splits x type-in-all x highlight; themes x fonts x sizes | `combos.py` | Win, Linux |
| Resume a cut transfer | `stress.py` | Win |
| A copy of the spreadsheet is kept before each save | `functional.py` "kept beside it" | Win |

## Windows only

| Feature | Proof |
| --- | --- |
| PowerShell, Command Prompt or WSL as the local terminal (Settings > Files and data) | desktop run: all three (WSL 1 with a small Linux, on the x64 machine; WSL 2 not tried) |
| A terminal in its own window, and closing it | desktop run |
| Starting the app again brings the open window forward; maximized is remembered; the close button asks while terminals are open | desktop run |
| `Ctrl+R` and `Ctrl+Shift+R` do not reload the app | desktop run |
| The log of a running session shows its size | `windows.py` |
| Ctrl+Shift shortcuts, AltGr on German and French layouts | desktop run, `unit.test.mjs` |
| Windows' title bar, and Windows caption buttons on the Settings panel | desktop run |
| Windows' ssh-agent | `windows.py` |

## Not in the Mac build either

These were on the request list but neither build has them: a compose bar, macros, a tmux option in the server form, and actions on a command's output. Snippets cover part of macros.

## Not the same on Windows

- Passwords in `hosts.xlsx` are plain text on both. The Windows Credential Manager is not used: the Mac build also ships with its Keychain support off.
- No glass or see-through window.
- Updates: no Updates page, install a newer build.

## Installing

| Step | Seen on the runners (x64 and ARM) |
| --- | --- |
| Downloaded installer | SmartScreen warns, publisher unknown: More info > Run anyway |
| Administrator (UAC) prompt | None. A non-administrator user installs and removes it |
| Firewall prompt, Credential Manager | None |
| Uninstall | Removes program, entry and shortcuts; saved servers stay unless asked |

## Needs a real PC

Sleep and wake, a second monitor, trackpad and touch, Pageant and hardware keys, a corporate proxy, a real Kubernetes cluster, WSL 2.
