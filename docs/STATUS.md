# Test status, version 0.4.2

## Resume, own window, sleeping tabs (December 28, 2026, not released)

- Linux test VM, on 0.4.5 plus these changes: 13 test files, 550 checks, 0 failed, including new ones `tests/u6.py` (sleeping tabs, 15), `u7.py` (resume, 21) and `u8.py` (own window, 18). Mac release build compiles
- Real Mac, separate test copy with its own data, on the 0.4.3 version of these changes: moving a local terminal out, typing, window size, Bring it back, the red button, `exit` and Close Terminal
- Not checked on the Mac: the new window with a server behind a jump host, right-click on the tab, resume and sleeping tabs
- Sleeping tabs, 10 tabs of 5,000 lines: stored cells fell from 2.0 million to 250,000. Actual Mac memory not measured

## 0.4.4 (December 28, 2026)

- Two rounds of bug hunting found and fixed 79 bugs (see CHANGELOG.md). Linux: all suites, 498 checks, 0 failed. Core reproductions 15 of 15. Big-file editor checked in the Mac web engine, 42 of 42.
- Big files (over about 200,000 characters) use CodeMirror, bundled as ui/vendor/cm.js.
- Known: in a big file, Edit > Undo from the menu after a cut or paste is checked only in a test harness; Cmd+Z works.
- Not checked: a real Kubernetes cluster, kubelogin, Touch ID, sleep and wake.

## 0.4.3 (December 28, 2026)

- All suites pass in the test VM: 492 checks, 0 failed.
- On the Mac: the update button took an installed 0.4.1-labelled build to 0.4.2 and reopened it. It then took 0.4.2 to the released 0.4.3, which connected and split. Eight lab terminals in one split tab took 300,000 lines each, then closed with no session left on the server.
- Looks, after reading current guidance (Apple, Linear, VS Code): dimmed bar icons and a softer divider. Connected tabs were tried and left out.
- Not checked: a real Kubernetes or k3s cluster, kubelogin, Touch ID, sleep and wake.
- Fixed in 0.4.4: the memory a 20,000 pod list kept, and slow typing in a 2 MB file.

## December 27, 2026: 0.4.2

- All test files pass in the Linux VM: layout 8, new 141, ui 68, fixes 14, cases 85, core 92, demo 33, review 24, six 25, and the every-control walk.
- Volume run: 210 quick opens and closes, 100 MB of output, 300 MB and 3000-file transfers with cancel, 180 tunnel starts and stops, 48 MB of logs searched, 20000 pods, 45 tabs.
- On the Mac with the lab server: connect, figures, Check for updates against GitHub, a pod shell from a pasted kubeconfig against a stand-in cluster, and its key file removed on close.
- Not checked: a real Kubernetes or k3s cluster, kubelogin, Touch ID, sleep and wake.


## December 27, 2026: 0.4.1

- Test VM: layout 8, new 141, ui 68, demo 32, fixes 14, review 24, no failures. cases 85, core 87 and every 2 passed earlier the same day, before the last window-only changes.
- Checked on the Mac with the lab server: connect, split, drag a tab into a split, the split list on hover, type in all, Files drag from Finder, right-click Download, delete, 15 tabs, light theme, the Settings window and its three buttons.
- Not checked: a real Kubernetes cluster, real servers, Touch ID, sleep and wake.

## December 24, 2026: every feature checked by hand on the Mac

Results are in `docs/MAC-CHECK.md` (kept local). Found and fixed there; all nine test suites then passed (Linux test machine). A second round of bad input, dropped connections and a tiny window found nothing. Released as 0.4.0. Not checked: Touch ID, sleep and wake, trackpad feel, a real cluster, real servers.

## December 24, 2026: pre-release round

- Test VM: ui 68, cases 85, new 133, fixes 12, core 86, demo 13, layout 8, every 2, review 19, no failures.
- Checked on the Mac: connect, Cmd+V, Cmd+C, right-click paste, right-click Download, drag from Finder to the file side bar, find, text size, split, close, search, Settings.
- Not checked on the Mac: the SFTP screen drag and drop, typing a sudo password, sleep and wake, Touch ID (Keychain is off), a real Kubernetes cluster, real servers behind a jump host.

## New design and new features, December 24, 2026 (not released, not installed)

The Mac app now has the core behind everything the approved demo does: Telnet, file transfer without SFTP, group settings, environment variables, agent forwarding, session logs, Kubernetes (read only), SSH key making, saved output and clipboard paste. Release build and `cargo test` (4 of 4) pass on the Mac. Built with `CI=1 bash build.sh`; the installed app was left alone.

In the Linux VM against real SSH servers: `ui` 68, `cases` 85, `new` 133, `fixes` 12, `core` 86 and `demo` 13 checks, all passing. `layout` 7 of 8, `every` (presses each control) passes on the screens rerun after its two fixes.

Open:
- `layout` at 640 wide: the split tab is cut off with the file side bar open and many tabs, and three font sample buttons on Appearance overflow. Left as designed.
- File transfer without SFTP moves files with shell commands, not the `scp` program.
- A pasted kubeconfig cannot be used to open a shell in a pod or follow logs.
- There is no This Mac button in the top bar; it is a row under Servers, as in the demo. The themes are the demo's four.
- Not tried in the native window: everything above.

Update, December 22, 2026, after the rename to Hatch: `ui.py` 68 of 68 and `cases.py` 83 of 83 pass again on Linux. Hatch builds on the Mac.

As of December 22, 2026, 22:00. IDs match the Test cases part of `PLAN.md`; IDs starting with A, and N6, F8, F9, F10, were added later in `tests/cases.py` (F7 means something else there: the SFTP screen).

## Passed

On Linux, real SSH servers, version 0.2.0. `tests/ui.py` 68 of 68, `tests/cases.py` 83 of 83:

- Login: key, password, keyboard-interactive, locked keys, certificate, jump hosts (one and two), proxies, revoked and changed server keys, frozen server (`SLOW=1`), more than ten sessions
- Root: `sudo su` with and without a password, wrong password, fake prompt gets nothing, servers that allow only `su`, servers that block root files
- Terminal, Vim, less, tmux, paste protection, search, prompt jumping, Cmd-click
- Splits, dragging, swap, type in all, restore after reopening
- Files as user and as root, editing, upload, download, copy between servers, broken upload
- Colors and own words, tunnels, snippets, 20 servers at once
- Spreadsheet: no password in any file, rows added by hand, full disk
- Saved logins, startup commands, default jump host, 100 tabs opened and closed

On the Mac: 0.2.0 builds and installs without errors (12 MB, limit was 40 MB). Nothing else in 0.2.0 has been checked there.

`tests/fixes.py` (5 of 5) covers the drop target, uploading over another owner's file or a symlink, and the selection across folders. The drop position on the Mac can only be checked by hand.

## Checked on this Mac, December 22, 2026, late

A test copy of the core on this Mac, with the interface in a browser, against the lab server. Not the native window.

Passed: first-time identity question (fingerprint matches), password login on lab-free and lab-ask, `sudo su` on both, amber root tab and root files, live CPU/memory/disk, file list, right-click Download, upload over a symlink keeps the link, a drop on the other split goes there (drop simulated), selection clears on folder change, terminal on this Mac from the top bar, no "Save in Keychain" or "Lock now", no password in the data folder.

Found and fixed: after anything was saved, "Save in Keychain" and the Keychain wording came back.

Not checked: the native window. Real Finder drag and drop, right-click in the app itself, glass and window buttons, trackpad in Vim, sleep and wake, copy and paste, memory use, installing. The access prompt for computer control was not answered.

Final Linux run on the current files, new design included: `cargo test` 1 of 1, `ui.py` 68 of 68, `cases.py` 85 of 85 (with `SLOW=1`), `fixes.py` 5 of 5.

## Checked in the app on this Mac, December 23, 2026

0.2.1, built and installed with `bash build.sh`, tested with screen control against the lab server.

Passed: password login, live figures, typing, file side bar follows the terminal, right-click Download (file arrived in Downloads, content right), real Finder drag and drop onto the split without focus (file landed in that split's folder), `sudo su` with the password filled in and amber tab, split right, terminal on this Mac, copy and paste, dragging the window by the top bar. Memory about 85 MB resident for the app and its web processes.

Fixed after this run: the Servers icon sat about 4 pt from the green window button; the top bar now starts 8 pt further right.

Not checked: drop onto the file list and drag back out to Finder, trackpad in Vim, sleep and wake, double-click zoom, Touch ID.

## Later on December 23, 2026

Bugs 5 to 9 and the split limit fixed, each reproduced first in `tests/fixes.py`. Linux: `cargo test` 1 of 1, `fixes.py` 12 of 12, `ui.py` 68 of 68, `cases.py` 85 of 85 (with `SLOW=1`). Rebuilt and reinstalled.

These fixes have not been checked in the app on the Mac: the testing stopped when another app's window ("Hackey") covered Hatch. Dragging a file out to a chosen place in Finder is not built; it saves to Downloads.

## Harsha's 15 points, December 23, 2026

Built, then added: see-through for the whole window, names on the top bar icons, the line under server groups removed. Linux: `new.py` 38 of 38, `ui.py` 68 of 68, `cases.py` 85 of 85 (with `SLOW=1`), `fixes.py` 12 of 12. Seen in the app on the Mac: SSH key login to the lab server, file list, top bar names, see-through layout. To check by eye: how see-through looks over your real desktop (screen captures hide other windows), and password login.

## To check on the Mac

New design, after building: window buttons centered in the 38 px toolbar, the window still drags by the toolbar, and the solid look (no glass) is right.

| ID | Do this | Must happen |
| --- | --- | --- |
| F7 | Drag files from Finder into the file list, and back out | Both directions work. **Failed in 0.1.0** |
| - | Right-click a server file, Download | The file arrives. **Failed in 0.1.0** |
| - | Type a new word in Settings > Highlighting | It is accepted and colored. Failed in 0.1.0, cause found and fixed |
| L10 | Sleep the Mac 10 minutes, wake it | Sessions reconnect |
| T15 | Scroll Vim with the trackpad | Smooth, right direction |
| C4 | Turn on Reduce Transparency and Reduce Motion | Solid surfaces, no movement |
| C5 | Compare each screen with the demo | Same layout. Look at the window buttons in the top bar too |
| D5 | Rebuild and reopen | See if Keychain asks again (likely, with no Apple certificate) |
| - | Copy and paste, a saved login | They work. Keychain and Touch ID are off (`keychain` feature), so nothing asks for them and passwords are gone after quit |
| M4, M5 | One terminal, then ten full tabs | Under 250 MB, then under 350 MB |
| M6 | Leave it idle 10 minutes | Processor use under 1% |
| I1, I3 | Install from the `.dmg`; remove the app | Opens like any app; the spreadsheet stays, nothing keeps running |
| I2 | Connect to a server on the home network | macOS asks once, then it works |

## Not built

- F3: resuming a broken transfer. Trying again works and leaves no half file
- S11: moving a terminal into its own window
- M1 to M3: sleeping tabs
- D4: locking the whole app

## Before the first push to GitHub

- I4: scan the code for keys and passwords. `lab123` in `tests/lab.sh` is only for the local test server
- `build.log`, `lab.log` and `dist/` are already kept out by `.gitignore`

December 23, 2026, after the audit's stress test: fixed the top bar with many tabs, the empty file panel after a drop, one Enter to reconnect a server's lost terminals, numbered tab names, and added editor colors, line numbers and Cmd+F (`ui/editor.js`). Linux: `new.py` 71 of 71, `ui.py` 68 of 68, `cases.py` 85 of 85, `fixes.py` 12 of 12. To check on the Mac: opening and typing in a file near 2 MB (slow in the Linux test engine), and the editor colors in both themes. The demo builds with the new editor but has not been published.

Later the same day, from his screenshots: split tab marked as one, centred top bar highlights, Files and its side bar at the right, SFTP button only on the Servers screen, thin dividers, tidier Servers pull-out, one Appearance settings page, five color schemes, highlight preview and saved word styles. Linux: `new.py` 85 of 85, `ui.py` 68 of 68, `cases.py` 85 of 85, `fixes.py` 12 of 12. To check on the Mac: see-through switching and dividers over a busy wallpaper (tests cannot show the desktop behind the window). `CLAUDE.md` still describes the old top bar and Settings sections.

Layout pass, December 23, 2026: `tests/layout.py` checks every screen at 640x400, 900x600, 1180x740 and 1920x1080 with up to 20 tabs and 8 panes (nothing off the window or overlapping, no cut text, terminals fill their pane) and passes. Fixed from it: split tab in narrow or crowded bars, the tab count with one tab, dialogs opening scrolled past their title. Full screen, minimize and restore still need a look on the Mac.

Tests now run with `bash tests/vm.sh <file>`, which keeps the test VM (`hatchui`) stopped between runs. `bash tests/vm.sh delete` removes it.

`tests/every.py` presses every control on every screen (about 6 minutes) and reports unnamed or dead controls and script errors. `ONLY='editor,find' bash tests/vm.sh every` runs some screens only.

