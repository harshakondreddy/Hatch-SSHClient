# Instructions for coding agents (and new contributors)

Hatch is a small SSH client for Apple Silicon Macs: a Rust core (Tauri 2) in `src-tauri/`, and a plain JavaScript interface in `ui/` with no build step.

Read in this order:

1. [docs/DEVELOPING.md](docs/DEVELOPING.md): setup, build, release, code layout, traps that cost time, design rules, open items.
2. [tests/README.md](tests/README.md): how the tests run, what each file checks, how to add one.
3. [CHANGELOG.md](CHANGELOG.md) and [docs/STATUS.md](docs/STATUS.md): what changed, and what has and has not been checked by hand.

## The loop for a change

1. Read the code the change touches. `ui/api.js` is the only file that talks to the core; every command goes through `Core::call` in `src-tauri/src/lib.rs`.
2. For a change you can see, try it in the demo first (`python3 demo/build.py`, then serve `demo/site`). A new core command also needs its stand-in in `demo/`.
3. Make the change. Add or update a check in `tests/` that fails without it.
4. Run the files that cover it (`bash tests/vm.sh core`), then everything before a release (`bash tests/vm.sh` and `bash tests/vm.sh six u6 u7 u8`).
5. Build the Mac app (`CI=1 bash build.sh`) and check by hand what a browser test cannot show.
6. Add a line to `CHANGELOG.md`. Say what was not tested.

## Rules

- Do not push, tag or release without the owner asking.
- Run the tests only in the test VM or a throwaway machine: they create and delete Linux users and SSH servers as root.
- Test only against the lab VM or the test VM, never against real or work servers.
- Never commit saved data (`hosts.xlsx`), passwords, keys, kubeconfigs, or real server, company or host names. This repository is public.
- Keep the security rules in `docs/DEVELOPING.md`: pasted keys and passphrases never reach a file, saved passwords never go back to the window or into a log, and the root password is typed only at the app's own prompt.
