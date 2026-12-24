# Hatch

A compact SSH client for the Mac: terminals, split panes, files as your user or as root, SFTP, tunnels, snippets and your own highlight words. No cloud, no accounts.

For Apple Silicon Macs (M1 or newer), macOS 13 or later. It does not run on Intel Macs, Windows or Linux. Formerly called SSHClient; the code and data folder keep that name.

![A terminal with the file list of the same server beside it](docs/screenshots/terminal-and-files.png)

*Screenshots are from the demo version of the interface, with made-up servers.*

- [Tech stack](#tech-stack)
- [Download and install](#download-and-install)
- [First steps](#first-steps)
- [Features](#features)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Security](#security)
- [Your data, backup and uninstall](#your-data-backup-and-uninstall)
- [Build it yourself on a fresh Mac](#build-it-yourself-on-a-fresh-mac)
- [Publish a new release](#publish-a-new-release)
- [Code and tests](#code-and-tests)

## Tech stack

| Part | Built with |
| --- | --- |
| App shell | [Tauri 2](https://tauri.app), a native macOS window with a web view |
| Core | Rust: SSH, SFTP, jump hosts, proxies and tunnels with [russh](https://github.com/warp-tech/russh), async with Tokio |
| Interface | Plain JavaScript, HTML and CSS, terminals with [xterm.js](https://xtermjs.org), no build step |
| Storage | One `.xlsx` spreadsheet |
| Tests | Python and Playwright against real Linux SSH servers |
| Releases | GitHub Actions on a macOS runner |

## Download and install

1. Open [Releases](https://github.com/harshakondreddy/Hatch-SSHClient/releases/latest) and download `Hatch-<version>.dmg`.
2. Open the file and drag **Hatch** to **Applications**.
3. Open Hatch. The first time, macOS blocks it, because the app is not notarized by Apple.
4. Open **System Settings > Privacy & Security**, scroll down, choose **Open Anyway**, and confirm.

If macOS says the app is damaged, remove the download mark and open it again:

    xattr -cr /Applications/Hatch.app

The first time you connect to a server on your own network, macOS asks for permission to use the local network. Allow it.

To update, quit Hatch and repeat the steps with the newer file. Your servers and settings stay.

## First steps

1. **Add a server:** `Servers` > `Add` (⌘N). Enter the address and how to log in: password, SSH key file, saved login, or ask each time.
2. **Or connect without saving:** type `user@host` or `ssh -p 2222 user@host` in the search box and press Return.
3. **Connect:** double-click the server.
4. **Bring your existing hosts:** `Import` reads `~/.ssh/config`, including jump hosts.

## Features

### Connecting
- Password, SSH key file (with passphrase), pasted private key, keyboard-interactive, SSH certificates
- Saved logins: one user name with a password or key, used by many servers
- Jump hosts (one or more hops), and a default login and jump host for every server
- SOCKS5 and HTTP proxies
- Server identity check against `~/.ssh/known_hosts`, with a warning when a key changes
- A lost or frozen connection is noticed; one Enter reconnects every lost terminal of that server
- Works with servers that limit sessions, by opening a second connection

### Root
- `sudo su` with one setting per server, with or without a sudo password
- Root tabs show an amber name, and the file list follows into root
- A `sudo su` you type yourself is noticed too
- Startup commands, for every server or for one

### Servers screen
![Servers in groups, with production in red](docs/screenshots/servers.png)

- Grid or list, groups that fold, search by name, address or user
- Add, edit, duplicate, delete, import from `~/.ssh/config`
- Point at `Servers` for a quick pull-out list; search everything with ⌘K
- **Run on many:** one command on several servers, with select all or a whole group, as root if you want
- Reopen the tabs you had last time

### Terminals
![Three terminals split in one tab](docs/screenshots/splits.png)

- Tabs, numbered per server, with a list of all tabs when there are many
- Split right and down, drag panes and bars, enlarge one pane, or move it to its own tab
- **Type in all terminals** at once. Servers in a group containing `prod` are left out until you include them
- A terminal on this Mac
- Find with a match count, clear, jump between prompts, Cmd-click a path to show it in Files
- Copy on select; a preview before pasting several lines as root or into a `prod` server
- Vim, less, top and tmux work, with wheel scrolling

### Files (side panel)
- Opens beside the terminal and follows its folder; typed path, hidden files on or off
- Browse as your user or as root
- Upload, download, drag and drop from Finder, several files at once
- New file or folder, rename, duplicate, delete, permissions, copy path
- Downloads go to your Downloads folder
- Each transfer shows size done and speed, and can be cancelled
- A cut upload does not replace the real file, and the half file is removed later

### File editor
![Editing a shell script on the server](docs/screenshots/editor.png)

- Edit text files up to 2 MB, saved back to the server
- Colors for YAML, JSON, shell, config and log files, line numbers, ⌘F
- Or open the file in Vim

### SFTP screen
![This Mac on one side, a server to pick on the other](docs/screenshots/sftp.png)

- This Mac on one side, a server on the other, or two servers
- Copy between them, several sessions, a transfer list with cancel

### Tunnels and snippets
![A saved tunnel and the form for a new one](docs/screenshots/tunnels.png)

- Local, remote and SOCKS tunnels, listening on this Mac only
- Snippets: saved commands, several lines, with `{blanks}` to fill in before running

### Highlighting and looks
![Your own highlight words and the built-in colors](docs/screenshots/highlighting.png)

![Theme, terminal colors and font settings](docs/screenshots/appearance.png)

- Built-in colors for errors, warnings, healthy states, addresses, paths and dates
- Your own words, filled or colored text, matching capitals or whole words
- Dark, light or match the Mac; compact or comfortable spacing; see-through window
- Terminal color schemes, fonts, size and cursor style
- Top bar figures: CPU, memory, disk, network speed, response time

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| ⌘T | Servers |
| ⌘K | Search servers and actions |
| ⌘N | Add server |
| ⌘\ | Split right |
| ⇧⌘\ | Split down |
| ⌘W | Close terminal |
| ⌘F | Find in terminal |
| ⇧⌘K | Clear terminal |
| ⌘B | Files |
| ⇧⌘] / ⇧⌘[ | Next / previous tab |
| ⌘1 to ⌘9 | Go to tab |
| ⌘↑ / ⌘↓ | Jump between prompts |
| ⌘= / ⌘- | Bigger / smaller text |
| ⌘, | Settings |

## Security

Read this before you use it on important servers.

- **Saved passwords are plain text** in `~/Library/Application Support/SSHClient/hosts.xlsx`. The file can be read only by your user (mode 0600), but anyone who gets the file can read the passwords. Do not share or sync it. If you do not want this, choose **Ask me** or use SSH keys.
- Pasted keys and passphrases stay in memory until you quit. They are never written to a file.
- A saved password is never shown again in the app.
- The root password is filled in only at a prompt that carries the app's own random number, so a fake prompt gets nothing.
- Server keys are checked against `~/.ssh/known_hosts`, the same file the `ssh` command uses.
- There is no account, no cloud and no telemetry. The app connects to the servers, proxies and tunnels you set up.
- The app is signed without an Apple developer certificate and is not notarized. Releases are built by GitHub Actions from the code in this repository.
- Personal project, not independently audited.

## Your data, backup and uninstall

Everything you save is in one spreadsheet:

    ~/Library/Application Support/SSHClient/hosts.xlsx

Settings > Files and data > Spreadsheet opens it.

- **Back up or move to another Mac:** copy that file to the same place on the other Mac while Hatch is closed. It contains your passwords, so move it safely.
- **Start fresh:** quit Hatch and delete that folder.
- **Uninstall:** delete Hatch from Applications, then delete that folder.

## Build it yourself on a fresh Mac

You need an Apple Silicon Mac with macOS 13 or later, and about 5 GB free. Xcode is not needed.

1. Install Apple's Command Line Tools and wait for it to finish:

        xcode-select --install

2. Get the code:

        git clone https://github.com/harshakondreddy/Hatch-SSHClient.git

3. Build:

        cd Hatch-SSHClient && bash build.sh

The script installs Rust in your home folder if it is missing (no password, no system changes), builds the app, puts it in Applications and opens it. The first build takes 5 to 10 minutes. The installer to share is in `dist/`. If something fails, see `build.log`.

To update later: quit Hatch, then `git pull && bash build.sh`.

## Publish a new release

Releases are built only when you start the job by hand. Commits, pushes and tags do not start anything.

1. Change `version` in `src-tauri/Cargo.toml` and `src-tauri/tauri.conf.json`, and add a `## <version>` section to `CHANGELOG.md`.
2. Run `cargo check` in `src-tauri` so `Cargo.lock` gets the new version, then commit and push.
3. On GitHub: **Actions > Release > Run workflow**.

The job builds the app on a GitHub Mac, creates the tag `v<version>` and publishes the `.dmg` under Releases. It stops if that version is already released.

## Code and tests

- `src-tauri/src/lib.rs`: the core behind one function
- `ssh.rs` logins and connections, `term.rs` terminals and root, `files.rs` files, `tunnels.rs`, `store.rs` spreadsheet, `secrets.rs` secrets in memory, `hostkeys.rs` server keys
- `main.rs`: window and menu
- `ui/`: the interface, plain JavaScript with xterm.js, no build step
- `demo/`: the same interface with made-up servers. `python3 demo/build.py` writes `demo/site`

The tests need Linux and root, because they create temporary users and SSH servers. On a Mac, `bash tests/vm.sh` runs them in a throwaway Linux VM (needs [Lima](https://lima-vm.io)). On a throwaway Linux machine (openssh-server, tmux, vim, curl, Python with `playwright`, `openpyxl`, `pillow`):

    cd src-tauri && cargo build --no-default-features --features dev && cd ..
    export DEVSERVER=$PWD/src-tauri/target/debug/devserver
    python3 tests/ui.py && python3 tests/cases.py && python3 tests/fixes.py

`bash tests/lab.sh` starts a small Linux server on your Mac to try the app against.

## Not built yet

Resuming a broken transfer, moving a terminal to its own window, sleeping tabs, and locking the whole app.

## License

[MIT](LICENSE)
