# Tests

The tests drive the real interface (`ui/`) in a headless browser, on the real Rust core, against real SSH servers. The core runs as `devserver` (`src-tauri/src/dev.rs`), a test-only build that serves the same commands the app uses.

## Run them

On a Mac (needs [Lima](https://lima-vm.io): `brew install lima`):

    bash tests/vm.sh                  # layout new ui fixes cases core demo review every
    bash tests/vm.sh six u6 u7 u8     # the rest
    bash tests/vm.sh core             # one file
    SHOW=. bash tests/vm.sh core      # every line, to see where something hangs
    LIMIT=1800 bash tests/vm.sh new   # allow a slow file more than 900 seconds
    ONLY=editor,find bash tests/vm.sh every   # some parts only
    bash tests/vm.sh delete           # remove the VM

The first run creates an Ubuntu VM called `hatchui` and installs what is needed; later runs reuse it and stop it afterwards. All files take 20 to 25 minutes.

On a throwaway Linux machine, as root (openssh-server, tmux, vim, curl, Rust, and Python with `playwright`, `openpyxl`, `pillow`, plus `playwright install --with-deps chromium`):

    cd src-tauri && cargo build --no-default-features --features dev && cd ..
    export DEVSERVER=$PWD/src-tauri/target/debug/devserver
    python3 tests/ui.py

**Never run them on a machine you care about.** They add and delete users (`scask`, `scfree`, `scnone`), a sudoers file and SSH servers.

## Read the result

Each file prints `ok` or `FAIL` for every check and ends with `N checks, M failed`. **The exit code is 0 even when checks fail**, so read that last line; a missing last line means the file crashed or timed out. `tests/vm.sh` shows only failures and totals.

A failure on a busy machine can be a timeout: run that file again alone before changing code. On an 8 GB Mac, run one VM at a time.

## Windows

`windows_desktop.py` (`desktop.yml`) and `windows_install.py` (`install.yml`) drive the installed app and the installer on a runner's desktop. `windows.py` and `windows_app.py` run on Windows only; `windows_sshd.py` and `windows_every.py` also run on Linux. All four run in `.github/workflows/windows.yml`; see [docs/WINDOWS.md](../docs/WINDOWS.md).

## What each file checks

| File | Checks | Covers |
| --- | --- | --- |
| `ui.py` | 68 | The basics end to end: host keys, logins, root with and without a password, splits, Vim, files, tunnels, a local terminal, reconnect, the spreadsheet. It also holds the shared setup the other files reuse. |
| `cases.py` | 85 | The longer test list: login, root, terminal, splits, files, colors, tunnels, startup commands, the SFTP screen. |
| `new.py` | 145 | Server form, SSH keys, typed `user@host`, defaults, themes, many tabs, the file columns, the editor. |
| `core.py` | 97 | The Rust core: group settings, variables, agent forwarding, telnet, SCP, session logs, new keys, Kubernetes with a stand-in `kubectl`. |
| `fixes.py` | 17 | Earlier bugs: drop target, uploads over owned files and links, selection across folders, late answers from the server, a folder changed while a question was open. |
| `layout.py` | 8 | Every screen at several window sizes: nothing off screen, overlapping or cut. |
| `demo.py` | 33 | Open all, multi-select, drag to a group, Reconnect, snippet fill-in, Telnet and SCP from the form. |
| `review.py` | 24 | Findings from the pre-release reviews. |
| `six.py` | 25 | Production tabs, log search, links through a server, the finished-command dot, reconnecting to the same folder. |
| `every.py` | 2 | Presses every control on every screen; reports unnamed or dead ones and script errors. |
| `u6.py` | 16 | Sleeping tabs. |
| `u7.py` | 21 | Resuming a cut upload or download. |
| `u8.py` | 23 | A terminal in its own window. |
| `functional.py` | 94 | Each feature at its edges, over SFTP and SCP: awkward file names, the editor's rules, cancelled transfers, changed host keys, snippets in a real shell, the spreadsheet edited or damaged, nonsense requests. Also runs on Windows. |
| `e2e.py` | 32 | Whole tasks by clicking and typing, from an empty server list to a restart. Also runs on Windows. |
| `ux.py` | 70 | The window itself: forms and what they refuse, double-clicks, dialogs and the keyboard, small windows, long names, contrast in both themes, names for screen readers, text never run as a page, the words a Windows user reads, random clicking. Also runs on Windows. |
| `combos.py` | 108 | Features together: every kind of key with and without a jump host and startup commands, splits with type-in-all and highlight words, every theme, font and text size at three window sizes, a long path in a narrow SFTP pane |
| `stress.py` | 41 | Pressure: 30 terminals, 50 MB of output, 2000 files (500 on Windows), 400 tunnelled connections, a line cut mid transfer, 2000 servers. Fails if a connection is left open. Also runs on Windows. |

Unit tests: `cargo test` in `src-tauri` (the core; the cases are in `src-tauri/src/unit/`) and `node --test tests/unit.test.mjs` (split layout, highlighting, Windows keys and paths). `functional.py`, `e2e.py` and `stress.py` share `sshd_harness.py`, which starts its own two SSH servers in a temporary folder.

Counts are from 0.4.6 and grow as checks are added.

## What these tests cannot show

Check by hand on a Mac: dropping files from Finder, window glass, real separate windows, native menus, sleep and wake, trackpad scrolling in Vim, memory use, and a real Kubernetes cluster. `bash tests/lab.sh` starts a Rocky Linux server on your Mac to try the app against.

## Add a check

`ok('what should be true', condition, detail_shown)` records one check. `ui.py` is the base: the other files take its setup (`HEAD`) and cleanup (`TAIL`) as text and put their own steps between. For a new file, use the helpers in `common.py`, as `u6.py` does:

    from common import run
    run(r'''
        servers([H1('a','alpha')]); conn('a'); trust(); until(lambda:live()==1)
        ok('a terminal opens', panes()==1)
    ''', 'mine')

Useful there: `api(cmd, args)` calls the core, `see(text)` waits for terminal text, `ent(command)` types a command, `until(fn)` waits for a condition, `sh(command)` runs a shell command in the VM. Type with real key presses; filling a field can hide a broken key handler.
