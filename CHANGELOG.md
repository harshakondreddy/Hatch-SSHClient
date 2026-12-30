# Changes

## Unreleased

- Fixed, on the Mac too: with "sudo su", the first output of a command run as root could be lost. "Run on many servers" then showed part of the result, and on a server without SFTP a file could open empty or cut short.
- Fixed, on the Mac too: a rename, new folder, delete, upload or copy now goes to the folder and user chosen when it was asked, even if the list has moved on.
- Fixed, on the Mac too: a file or a save that answered late could replace what was opened meanwhile, or overwrite another file's editor.
- Fixed, on the Mac too: an upload could lose both the old and the new file if the server's rename did not answer. Large downloads on slow links no longer give up after 10 seconds.
- Fixed, on the Mac too: saving a typed password could delete a server just added in the spreadsheet by hand.
- Fixed, on the Mac too: a tunnel switched off or removed while connecting no longer shows as up, and a double-click on the SFTP copy arrows queues the files once.
- Windows: with Command Prompt or WSL as This PC, "Go here in the terminal" and inserted paths are written for that shell.
- Windows: files on This PC no longer show made-up permission numbers, and the Local terminal choice in Settings looks like the other choices.
- Fixed, on the Mac too: a slow folder listing that arrived after a newer one replaced it behind the screen. Clicks on the files then did nothing, and an upload or new file could go to the other folder.
- Fixed, on the Mac too: in a narrow window the user and root switch above the file list was cut to "r...".
- Windows: the two color schemes named after the Mac are shown as Soft Dark and Soft Light.
- Windows: the log of a running session no longer shows as 0 B, and counts toward the space limit.
- In a narrow window the drive letter in the SFTP path is no longer cut off, and the path arrows no longer draw over the names.
- The empty pill next to the close button of This PC's file panel is gone.
- Windows: the Settings panel has Windows' own minimize, maximize and close buttons at the top right, and Settings > Files and data can make This PC open Command Prompt or WSL in place of PowerShell.
- The bottom bar no longer shows `NaN%` memory or `NaN B/s` for a server that does not report them the Linux way. On Windows the default terminal font is named for what it is, Cascadia Mono.
- Hatch builds and runs on Windows (x64, unsigned): PowerShell as the local terminal, Windows' ssh-agent, Ctrl+Shift shortcuts, built by GitHub Actions. See docs/WINDOWS.md. Tested only on GitHub's Windows machines, not by hand on a PC.
- Fixed, on the Mac too: running a command on a jump host and a server behind it at once could end the second with "Disconnected".
- Fixed, on the Mac too: unusual output from a server could make a session log use more and more memory.
- Fixed, on the Mac too: a double-click on "Add" or "Add and start" could save a snippet or a tunnel twice.
- Fixed, on the Mac too: four switches and fields in Settings had no name for screen readers.
- Fixed: the empty Tunnels screen showed "${here}" instead of the computer's name.
- Fixed: "Match Windows" was cut off in the theme choice.
- Fixed: saving while Excel had hosts.xlsx open showed a bare Windows error number. It now says to close it there.
- Fixed: downloading a file named like a Windows device (COM¹, LPT²) is renamed, as the others are.
- Fixed, on the Mac too: opening a named pipe or other special file in the editor hung instead of saying it is not a regular file.
- Fixed: a change that finished saving after you had left the Servers screen could raise an error in the window.

## 0.4.6

- With many tabs, a terminal dragged out of a split onto the right of the top bar becomes its own tab. It could go into a tab that was scrolled out of sight.
- The pull-out server list is wider and no longer cuts a name shorter when you point at it.
- The list behind "N tabs" can close a terminal: × on each line, or right-click for the tab menu.
- With several servers selected, the Connect bar sits beside This Mac instead of at the bottom.
- A file upload or download that is cut off keeps what arrived, and Resume carries on from there. Not for servers that only have SCP, or for copies from one server to another: those start again
- A terminal can move to a window of its own: right-click its tab, or Window in the menu bar. Closing that window brings it back
- Tabs you have not looked at for 5 minutes sleep to save memory. They stay connected and wake at once. Settings > Appearance turns it off
- Cmd+A in a server form no longer highlights the labels.
- Dark mode is pure black and light mode pure white by default, in the terminal and behind the screens. A color scheme picked by hand stays.
- Settings > Highlighting: the built-in highlighting can be filled or colored text only, like your own words.
- Kubernetes: the screen says which server it is reading from and for how long, shows the namespace box at once, and a server that no longer answers gives a message after 10 seconds instead of staying on "Reading…".
- Kubernetes: kubectl on a server runs inside your login shell, so KUBECONFIG, proxy settings and aliases from your startup files apply, as in a terminal.

## 0.4.5

- Update and restart no longer asks a second time before closing open terminals.
- A terminal picked from a split tab's pane list is the one you see, so snippets and Cmd+W never reach a hidden one.
- Run on many keeps its results when a password question is cancelled.
- Terminals keep the right size after a quick drag and drop and when the file panel hides.
- A password question that was waiting is no longer cancelled by what you pick in search. A tab dropped on the Servers screen no longer merges into a split. Quit does not discard a half-filled server form.
- Typing stays in the terminal after clicking a pane's edge, the figures, the file panel's buttons or closing a menu.

## 0.4.4

- Large files (over about 200,000 characters) type and scroll normally in the editor. A key took up to 0.4 s at 2 MB; it now takes about 0.02 s. They are drawn by CodeMirror (MIT, built into the app, loaded only for such files).
- A long pod list no longer leaves Hatch holding a few hundred MB: the cluster's answer is read one entry at a time.
- In a split, the name pill fades when text reaches under it, and returns when pointed at.
- A copy from one server to another keeps file permissions, so a private key stays private and a script stays runnable.
- Run on many is no longer cut off when another terminal or run finishes, and a killed or interrupted command no longer counts as success.
- Jump hosts: an edited one is used at once, and one opened after a server behind it now shows figures and lost connections.
- Changing a server's file transfer or root setting takes effect while connected. A file session closed while connecting stays closed.
- Startup commands run without waiting when you log in as root on a server set to become root.
- Very long file names transfer. Changing only the capitals of a name on This Mac works. IPv6 addresses can be typed. SCP says plainly when a folder has the same name. Session logs keep accented letters.
- A Settings checkbox could delete a server after a server form had been used. The Session logs page could stop a login from saving.
- Return no longer skips the "Paste as root?" question or sends a second Return after a snippet.
- A command picked in search shows its terminal. Deleted or hidden servers are no longer connected with a selection.
- Saving a server with its own saved password keeps that password as its login.
- Duplicate tab, Shift-click in SFTP and renamed SFTP sessions behave as expected.
- A file that has stray old-Mac line endings opens read only, so saving cannot change them.
- Security: a file or folder name with control characters can no longer run commands in the terminal. A sudo password question is withdrawn once sudo stops waiting, so the password cannot land in the shell. A stray byte in known_hosts no longer hides a changed server key or empties the file. Files being saved or uploaded are private until they are whole.
- Kubernetes: secret values stay covered when you switch kind while they load, late answers no longer replace newer ones or pop up after you leave, slow clusters no longer run out of connections, and k3s works for shells and live logs.
- Under load: tunnels survive running out of open files, a tab closes during a large paste and stops its program, and tabs closed while connecting leave nothing open.
- A read-only file is refused without leaving a copy behind. Auto-reconnect keeps trying behind a jump host. Logging in as root works without sudo. An output you want to read stays after leaving root. Folder uploads pass over broken links, folder permissions are kept, Open in Vim keeps root, and ~ works in the path box.
- Small windows and long names: Kubernetes counts, long user names beside files and SFTP, the SSH key type, split tab names and typed addresses are no longer cut.

## 0.4.3

- A narrow split pane no longer hides its prompt under the name pill
- A calmer top bar: icons stay dim until you point at them
- A finished command marks its tab orange, apart from the blue dot for new output
- Long server, cluster, file and tunnel names stay inside their lists, chips and sheets
- The Kubernetes kind list and split tab names stay usable in a small window
- Tab stays inside an open sheet
- Switching a tunnel off and on quickly no longer says the port is in use
- Update notes read as plain text

## 0.4.2

- Safety: after a reconnect, Hatch types `cd` only for a plain folder name, and never when a startup command runs
- Opening many terminals to one server at once, or many reconnecting together, now all connect
- **Check for updates** in Settings: Hatch downloads the new release, checks it, and restarts into it. No more installer
- Pod shell and live logs work with a pasted kubeconfig too. It is in a private file only while that terminal is open
- A detected system shows its logo in place of the server icon, instead of two letters. A Linux without a logo shows the penguin (logos from Simple Icons)
- A red ring on the tabs of production servers, also in the list of a split tab
- Search across all session logs
- Cmd-click a server's "localhost" link, or one only the server can reach, and it opens through a tunnel
- A tab you left gets a dot when a command longer than 10 seconds ends
- Reconnect automatically is on for new setups, and goes back to root and to your folder. The Mac stays awake while a command runs. A silent link is given two minutes instead of one
- `kubectl` comes inside Hatch: paste a kubeconfig and nothing needs installing. It also works in the terminal on this Mac
- k3s: a server with only `k3s` works, and its admin kubeconfig is found
- A clear message when the cluster cannot be reached, or the kubeconfig points to 127.0.0.1
- The terminal on this Mac has a colored prompt and colored `ls`. A prompt you set yourself is left alone

## 0.4.1

Added:
- Detect the server's system after login and show a small badge in the lists (can be turned off)
- Drag a tab onto another tab to open it in that split view
- Bright colors for bold text (can be turned off)
- Settings opens as a movable window over your terminals, so changes are seen as you make them
- Files dragged from Finder are taken only by the Files panel, not by the terminal
- Uploads and downloads show their progress in the Files panel and stay a moment after they finish
- The snippets list and the server list open and close at once when you point at them
- The selected tab and pane no longer have a blue ring; unfocused panes are dimmed a little
- Resting on the +1 of a split tab lists its terminals
- Tabs no longer turn amber for root: names are plain and the dot is green when connected
- The list of Kubernetes clusters is centered, like Servers
- Your highlight words can be edited
- Each terminal in a split shows its name with a close button; drag it by the name
- The SFTP server list uses its panel's width; Connect no longer covers an address; cut names can be read by pointing at them
- The add server form has its own Log in heading
- Settings opens bigger, can be resized from its corner and remembers the size; its text grows with it
- In Type in all, a pane that is left out says so and has an Include button
- The selected tab is a clearly lighter block, the others sit back
- A thin bar under the tabs shows there are more to the left or right
- The 'Typing to' button is gone; the Type in all button turns orange while it is on
- The Top bar switches in Settings are a compact grid
- Response time and network speed stay on a wide window even with many tabs open
- The Settings window has the Mac buttons at its top left: close, minimize to a small bar, and maximize
- The list of a tab's terminals no longer has a tooltip sitting on top of it
- Double-clicking a label in Settings no longer highlights it blue
- The font size bar no longer slips while you drag it
- Terminal colors: Pitch Black replaces Midnight and Pure White replaces Solarized
- A setting, off by default, that reconnects by itself after a network failure

Fixed:
- Kubernetes showed only an error on real clusters: volume claims were asked for by a name kubectl does not have
- The Kubernetes list still shows when the counts cannot be read

## 0.4.0

- New design from the demo: many servers at once, group settings, snippets with `{fill in}`, type in all terminals
- **Kubernetes** screen, read only: kubectl on a server, or on this Mac with a kubeconfig file or pasted text. A pasted kubeconfig is never written to a file
- **Session logs**, on by default, kept 2 or 5 days, at most 50 MB. They hold what the server prints
- Environment variables and SSH agent forwarding, per server or group
- **Telnet** servers, and files over **SCP** for servers without SFTP
- New SSH key (ED25519 or RSA 4096) in `~/.ssh`; save a terminal's output to Downloads
- Fixed: an edited server kept connecting to the old address or user; deleting in SCP mode could remove the wrong folder; a full disk could lose the file being saved
- Fixed: right-click paste pasted the selected text instead of the clipboard; sessions ended by the server now stay on screen
- Fixed: Kubernetes Describe, Logs and YAML; users limited to one namespace
- Fixed: Escape in Find or the path box no longer reaches the server; the server search starts empty; no quick connect for a saved name
- Fixed: pod terminals are named after the pod and no longer show the setup line; Telnet shows only its own settings; two-line snippets read correctly; native menus follow the theme
- Fixed: the Import list shows which servers go through a jump host

## 0.3.0

- **Passwords are now saved in the spreadsheet**, as plain text, in a file only your user can read. Pasted keys and passphrases are still kept only until you quit
- Server form: the jump host switch is at the top and its section shows only when on. Log in with a password, an SSH key file, a saved login, or be asked
- Type `user@host` or `ssh -p 2222 user@host` in the search box to connect without saving
- Login, jump host, startup commands and welcome text for all servers moved from Settings to **Defaults** on the Servers screen
- Bigger top bar buttons, a close button on every tab, the Servers icon centered
- Terminal colors work in light mode too. New: Matrix, Forest, Paper, Solarized, Sepia
- A see-through switch for the whole window: top bar, terminal, file lists and screens
- With Comfortable spacing, the top bar icons show their names
- Fixed: a stray thin line under each server group in light mode
- Fixed: the Defaults window put its help text one word per line, under the command boxes
- Fixed: a narrow file side bar shows access as three digits, so names are not cut
- Fixed: a disconnected tab no longer shows a greyed-out file toolbar
- Fixed: the password question closes when the server stops waiting, and the terminal says why
- Fixed: Duplicate keeps the saved password
- Fixed: with many tabs the top bar no longer piles up. Buttons stay put, tabs scroll, and a tab count lists them all
- The file side bar uses the terminal's colors
- File editor: colors for YAML, JSON, shell, config and log files, line numbers, and Cmd+F
- After a drop, one Enter reconnects every lost terminal of that server
- Terminals of one server are numbered, and a split tab is framed as one
- Fixed: no empty file panel is left after a disconnect
- Files sits at the right of the top bar and its side bar opens on the right; the SFTP button shows only on the Servers screen
- A split shows as one marked tab; dividers are one thin line; the Servers pull-out list shows user and address
- Terminal and Appearance settings are one page; five terminal color schemes remain
- Saved highlight words can change style, capitals and whole word; the preview shows each control
- Fixed: CPU, memory and disk stay in the top bar when it is crowded
- Fixed: the editor marks the match while you type in Find
- Fixed: in narrow windows a split tab is no longer cut off, and dialogs open at their title
- When split panes would be too small to read, the current one is shown alone and the pane count lists the rest
- A `sudo su` you type yourself now shows as root and the file side bar follows it (you still type that password)
- Fixed: long folders scroll; shortcuts wait while a dialog is open; names sort f1, f2, f10; a very narrow side bar keeps the names; a cancelled login leaves no empty panel
- Fixed (safety): typing on the Servers screen, in Settings or over a dialog no longer reaches the terminal behind it
- Fixed: the file side bar is readable with any terminal colors in either theme; server search finds user names
- Snippets can be edited, hold several lines and ask before deleting
- A server whose saved login was deleted says so; Edit server has a Delete button
- Fixed: a dropped copy is explained in plain words; the Servers button opens the list from any page; Escape no longer leaves full screen; no empty gap in the full screen bar; numbered tabs keep their number
- Fixed: no strip is left where the file side bar was after a failed login; the window buttons no longer cover Servers after leaving full screen; Cmd-T puts the cursor in the search box
- Split right is now ⌘\ and Split down ⇧⌘\, because macOS can take ⌘D for Show Desktop
- Run on many has Select all, None and a group picker; Return saves a server and a click outside keeps the form
- Fixed: the default jump host applies to servers saved through the form; Ask me forgets the held password; a cut upload names the half file and removes it later
- Uploads, downloads and copies can be cancelled, and show how much is done and how fast
- The window reopens at the size and place you left it
- Terminal Find is a small box at the top right with a match count
- Fixed: the top bar gives way only when it is truly full; narrow windows no longer cut labels, paths or the Servers header
- Fixed: Settings no longer jumps to the top on a choice; see-through switches without a flash; top bar highlights are centred
- A grayer light theme, tinted highlights on light backgrounds, Compact and Comfortable apply to lists, menus and forms
- Settings > Terminal: font, cursor, and what the top bar shows
- File lists show sizes with units and who may read, write and run

## 0.2.1

- New design: a solid 38 px toolbar, the terminal edge to edge, one size scale. No window glass
- Fixed: with Keychain off, "Save in Keychain" came back after anything was saved
- Fixed: a file dropped from Finder goes to the split it is dropped on. Uploading over a file keeps its owner when you are root, and a symlink stays a link. The file selection clears when the folder changes
- Fixed: after a restart a saved login no longer says it has a password or pasted key that is gone
- Fixed: a drop on the Servers screen or Settings uploads nothing
- Fixed: a remote tunnel is shown as off when its connection drops
- Fixed: transfers use their own temporary name and remove it when they break
- Fixed: two servers set as each other's jump host show a message instead of hanging
- Fixed: splitting stops before a pane gets too small to use
- A little more space between the window buttons and the Servers icon
- Tested on Linux against real SSH servers, and partly in the app on the Mac: see `docs/STATUS.md`

## 0.2.0

- The terminal on this Mac opens from an icon in the top bar. It is no longer listed with the servers
- Keychain and Touch ID are off for now: passwords and pasted keys are kept until you quit
- The app is now called Hatch. Saved servers, logins and passwords stay where they were
- One slim top bar and a full-width terminal. Buttons show only when they are useful
- Servers in a grid or a list, with a pull-out list when you point at the Servers button. Double-click connects
- File side bar beside the terminal: upload, download, several files at once, typed paths, follows the terminal
- SFTP screen: this Mac on one side, a server on the other, with sessions and a transfer list
- Logins: a user name with a password, a key file or a pasted key, used by many servers.
- Jump host switch in the server form, and a default login and jump host for every server
- Several startup commands, for every server or for one
- Typing in all terminals reaches every tab. Production servers are left out until you include them
- Drag a terminal out of a split into its own tab, and reorder tabs
- Settings page with a Back button, any color for your words, and colors for the built-in rules
- Fixed: words could not be typed in Highlighting, snippet fields ignored typing, switching a tunnel off could freeze the app, some connections stayed open after closing a tab, Enter after a lost connection did nothing when the file list had the focus
- Also new: certificates, SOCKS and HTTP proxies, a second connection when a server allows only ten sessions, copying between two servers

## 0.1.1

- The file list updates by itself after a command changes files
- The wheel scrolls the page in Vim at once, also on servers where Vim has no mouse support
- The terminal shows `sudo su` instead of the app's helper name
- A close button for Find, no gray strip beside terminals, results line up in Run on many servers, no zsh message on this Mac

## 0.1.0

First version: login, root, tabs, draggable splits, files, editor, tunnels, snippets, run on many servers, highlight words, spreadsheet storage.
