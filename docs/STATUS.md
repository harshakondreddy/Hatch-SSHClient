# Test status, version 0.2.1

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
