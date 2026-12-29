# Working on Hatch from a new computer

Start here. It covers setup, build, test, release, how the code is laid out, the design rules, and what is still open.

## 1. What you need

- An Apple Silicon Mac, macOS 13 or later, about 10 GB free (build output and test VMs take most of it).
- Apple's Command Line Tools: `xcode-select --install`
- For the tests and the lab server: [Homebrew](https://brew.sh), then `brew install lima`
- Python 3 is only needed for the demo (`python3 demo/build.py`). The tests bring their own inside the VM.

Rust is installed by `build.sh` if it is missing. There is no Node step: `ui/` is plain JavaScript.

## 2. Get the code and build

    git clone https://github.com/harshakondreddy/Hatch-SSHClient.git
    cd Hatch-SSHClient
    bash build.sh

`build.sh` builds the app, puts it in Applications and opens it. `CI=1 bash build.sh` builds without installing; the app is then in `~/Library/Caches/SSHClient-build/disk/Hatch.app`. It downloads a pinned, checksum-checked `kubectl` and puts it inside the app.

The Cargo package, binary, bundle ID, Keychain service and data folder are still called SSHClient (the app's first name). Keep them, or saved servers are not found.

## 3. Your saved data is not in this repository

Servers, logins, snippets and settings are in `~/Library/Application Support/SSHClient/hosts.xlsx`. It holds saved passwords in plain text. To move to another Mac, copy that file yourself, with Hatch closed, to the same place. Never commit it.

## 4. Test

The full guide, with what every file checks and how to add one, is [tests/README.md](../tests/README.md).

    bash tests/vm.sh            # layout new ui fixes cases core demo review every
    bash tests/vm.sh ui core    # only some
    bash tests/vm.sh u6 u7 u8   # sleeping tabs, resume, own window
    bash tests/vm.sh six
    bash tests/vm.sh delete     # remove the test VM and free its space

The tests need Linux and root because they create temporary users and SSH servers, so `vm.sh` runs them in a Lima VM named `hatchui`. The first run sets the VM up (several minutes). A full run is 20 to 25 minutes. On an 8 GB Mac run only one VM at a time, or tests fail on timeouts.

| File | What it covers |
| --- | --- |
| `ui.py`, `cases.py`, `new.py`, `fixes.py` | screens, terminals, files, root, editor, earlier bugs |
| `core.py` | the Rust core against real SSH servers, Kubernetes with a stand-in `kubectl` |
| `layout.py`, `every.py` | every screen at several sizes; every control pressed |
| `demo.py`, `review.py`, `six.py` | the demo, review findings, the later features |
| `u6.py`, `u7.py`, `u8.py` (helpers in `common.py`) | sleeping tabs, transfer resume, terminal in its own window |

A lab server to click around in: `bash tests/lab.sh` (Rocky Linux, 127.0.0.1 port 2222; users and password are in the script). `limactl start lab`, `limactl stop lab`.

What a browser test cannot show is checked by hand on the Mac: dropping files from Finder, window glass, own windows, menus, sleep and wake, trackpad scrolling in Vim, memory use. `docs/STATUS.md` lists what has and has not been checked.

## 5. Demo

`python3 demo/build.py` writes `demo/site`, the same interface with made-up servers. Serve it locally (`python3 -m http.server -d demo/site`) to try a design change before it goes into the app. `demo/api.js`, `fake.js`, `session.js` and `extra.js` stand in for the core; when you add a command, add it there too.

## 6. Release

1. Set `version` in `src-tauri/Cargo.toml` and `src-tauri/tauri.conf.json`, add `## <version>` to `CHANGELOG.md`, run `cargo check` in `src-tauri`, commit and push `main`.
2. GitHub > Actions > Release > Run workflow. It builds on a GitHub Mac, tags `v<version>` and publishes the `.dmg`. GitHub's Mac machines can leave the job queued or fail to start; run it again.
3. Installed copies update from Settings > Updates (checked against GitHub's checksum).

## 7. Code

- `src-tauri/src/lib.rs`: everything goes through `Core::call(cmd, args)`; `Core::fast` is for input, size and acknowledgements.
- `ssh.rs` connections, logins, jump hosts, figures. `term.rs` terminals, root, startup commands. `files.rs`, `shellfs.rs` (SCP). `tunnels.rs`, `telnet.rs`, `kube.rs`, `logs.rs`, `extras.rs` (groups, keys), `store.rs` (spreadsheet), `secrets.rs`, `hostkeys.rs`, `update.rs`, `views.rs` (terminal in its own window). `main.rs` window and menu. `dev.rs` is for tests only.
- `ui/`: `api.js` is the only file that talks to the core. `app.js` main, `more.js` settings and sheets, `kube.js`, `editor.js`, `big.js` (large files), `sleep.js`, `pop.js`.
- Keychain is a Cargo feature that is off: secrets stay in memory until quit, apart from what is saved in the spreadsheet.

### Lessons that cost time

- `onkeydown = e => cond && f()` returns `false` and swallows every key. Use a block body. Test typing with real key presses.
- In Rust 2024, `if let Some(x) = lock().await.remove(..)` keeps the lock through the whole block and can freeze the app. Take the value out first.
- Tauri adds nonces to `style-src` and breaks xterm. Keep `dangerousDisableAssetCspModification: ["style-src"]`.
- A root password is filled in only at a prompt that carries the app's own random number, and only after the app asked for root. Keep it that way.
- bash servers send OSC 7 before each prompt; following folders, startup commands and hiding the welcome text depend on it.
- kubectl on a server runs inside the user's login shell, so that `KUBECONFIG`, proxy settings and aliases apply; markers cut what startup files print.

What differs on Windows is in `src-tauri/src/os.rs`, `ui/win.js`, `src-tauri/tauri.windows.conf.json` and a few `cfg(windows)` blocks ([WINDOWS.md](WINDOWS.md)).

## 8. Design rules

- Compact, light on memory, simple. No cloud, no accounts. Apple look: glass where chosen, system colors, capsule buttons. Pure black in dark mode, pure white in light mode by default.
- One slim top bar. Buttons show only when useful. Nothing appears in two places: the Servers screen holds what you save, Settings holds how the app behaves.
- One spreadsheet stores everything. Pasted keys and passphrases never go into a file; saved passwords are never sent back to the window or into a log.
- Double-click connects. SFTP logs in only after a server is picked. No welcome text, terminal size or "Become root" button.
- "All terminals" leaves out servers in a group whose name contains "prod" until they are included.
- Design changes go into the demo first, then into the app.

## 9. Open items (December 28, 2026)

- The Kubernetes screen staying on "Reading…" through a jump host: a fix is in 0.4.6 but has not been tried on the cluster where it happened. If it still happens, the screen now shows the server and the seconds; note the error.
- Settings is a movable panel inside the app, not a separate Mac window.
- The SFTP and Add server screens got small changes, not a redesign.
- Dragging a file out saves it to Downloads, not to a chosen Finder folder.
- Not built: locking the whole app. The Chrome version is on hold.
- Never checked: a real Kubernetes or k3s cluster, sleep and wake, trackpad scrolling in Vim.
