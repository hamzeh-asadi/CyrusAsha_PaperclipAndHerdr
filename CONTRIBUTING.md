# Contributing guidelines

Thank you for helping improve **Cyrus Asha Tech Team Desk**. Keep changes small, reversible and focused on the local loopback workflow.

## Before you start

- Read [README.md](README.md), [docs/DESK_REDESIGN.en.md](docs/DESK_REDESIGN.en.md) and [dashboard/SERVER_ARCHITECTURE.md](dashboard/SERVER_ARCHITECTURE.md).
- Keep the desk **loopback-only**. Changes that add network exposure, authentication bypass or automatic approval of agent permissions are out of scope for this version.
- Never commit real API keys, `dashboard/.env`, `dashboard/state/`, `test-tools/`, logs, databases, personal paths or screenshots of private boards. Use fake keys such as `sk-test-...` in tests.

## Development and tests

From the repository root:

```sh
python -m unittest discover -s dashboard -v
python -m unittest tests/test_paperclip_pm.py -v
node --check dashboard/i18n.js && node --check dashboard/desk.js
python dashboard/test_connectivity.py          # only against your own local Paperclip
```

Optional browser check (uses a fixed fixture, no real board or credentials):

```sh
NODE_PATH=test-tools/node_modules CHROME_BIN=/path/to/chrome node tests/ui/desk.cjs
```

See [dashboard/CONSTRUCTION.md](dashboard/CONSTRUCTION.md) for fixture scope, disposable Paperclip test-drive steps and screenshot notes.

## Change rules

- Add an offline test for every behavior change. For request retries, verify that a repeated request never duplicates issues or runs.
- Keep plan creation separate from execution: saving creates `backlog` issues and sends no prompt; only an explicit release may start work.
- `in_review` is not `done`. Never add automatic completion or self-approval.
- Update UI copy in **both** `fa` and `en` entries of `dashboard/strings.json` with matching `{placeholders}`. Do not replace translated text with HTML.
- Do not leak exception text, raw logs, keys, adapter environment or terminal output through API responses or screenshots.
- Update documentation when behavior, settings, endpoints or file locations change. Keep FA/EN guides aligned and use the brand **Cyrus Asha Technology** / **Cyrus Asha Tech**.
- Avoid new runtime dependencies. The dashboard and worker use the Python standard library; the browser UI has no bundler and no CDN.

## Submitting a change

1. Describe what changed and why.
2. List the checks you ran and their results. State clearly if a check could not run (for example real Herdr or a manual GUI check).
3. Keep unrelated formatting or refactoring out of the same change.
4. By contributing, you agree that your contribution is licensed under the repository's [MIT License](LICENSE).

## Reporting issues

- For bugs, include the version, Python/Node versions, the smallest reproduction and the exact error text with secrets and private paths removed.
- For security issues, follow [SECURITY.md](SECURITY.md) and report privately.
- Be respectful and follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
