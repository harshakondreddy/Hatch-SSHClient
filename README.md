# Hatch

A compact SSH client for the Mac: terminals, draggable splits, files as you or as root, tunnels, snippets and your own highlight words.

For Apple Silicon Macs (M1 or newer), macOS 13 or later. It does not run on Intel Macs, Windows or Linux. No cloud, no accounts. Formerly called SSHClient; the code and data folder keep that name.

## Install

1. Download `Hatch-<version>.dmg` from [Releases](https://github.com/harshakondreddy/Hatch-SSHClient/releases/latest).
2. Open it and drag Hatch to Applications.
3. The app is not notarized by Apple, so the first start is blocked. Open System Settings > Privacy & Security and choose Open Anyway.

## Build

    bash build.sh

It installs Rust in your home folder if needed, builds the app, puts it in Applications and opens it. The installer (`.dmg`) goes to `dist`. Xcode is not needed, only Apple's Command Line Tools.

## Release a new version

1. Change `version` in `src-tauri/Cargo.toml` and `src-tauri/tauri.conf.json`, and add a line to `CHANGELOG.md`.
2. Commit, then tag and push: `git tag v0.3.0 && git push origin main v0.3.0`

GitHub builds the installer and adds it to Releases. It is not notarized by Apple, so on another Mac the first start needs System Settings > Privacy & Security > Open Anyway.

## Where your data is

- Servers, logins, saved passwords, snippets, words, tunnels and settings: `~/Library/Application Support/SSHClient/hosts.xlsx`
- Saved passwords are plain text in that spreadsheet (mode 0600). Anyone who gets the file can read them, so do not share or sync it
- Pasted keys and passphrases: kept in memory until you quit, never written to a file
- Server identities: `~/.ssh/known_hosts`, shared with the normal ssh command

## Code

- `src-tauri/src/lib.rs`: the core behind one function
- `ssh.rs` login and connections, `term.rs` terminals and root, `files.rs` files, `tunnels.rs`, `store.rs` spreadsheet, `secrets.rs` passwords
- `main.rs`: window and menu
- `ui/`: the interface, plain JavaScript with xterm.js
- `demo/`: the same interface with made-up servers. `python3 demo/build.py` writes `demo/site`

## Tests

They need Linux and root, because they create temporary users and SSH servers. Use a throwaway machine or VM. Needs openssh-server, tmux, vim, curl, and Python with `playwright`, `openpyxl` and `pillow`.

    cd src-tauri && cargo build --no-default-features --features dev && cd ..
    export DEVSERVER=$PWD/src-tauri/target/debug/devserver
    python3 tests/ui.py; python3 tests/cases.py; python3 tests/fixes.py
