# Changes

## 0.2.1

- New design: a solid 38 px toolbar, the terminal edge to edge, one size scale. No window glass
- Fixed: with Keychain off, "Save in Keychain" came back after anything was saved
- Fixed: a file dropped from Finder goes to the split it is dropped on. Uploading over a file keeps its owner when you are root, and a symlink stays a link. The file selection clears when the folder changes
- Tested on Linux against real SSH servers. The Mac window itself has not been checked yet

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
