# Developing Open Liverpool

- Start from current main and keep related changes together in one focused pull request. Preserve other work in progress.
- Reuse the local virtual environment, Playwright downloads and raw source files when available. Build data only when its inputs or generator change.
- While editing, run the relevant pytest file or individual test with `.venv/bin/pytest`. Use `./check smoke` for a quick Chromium check of search, figures, maps, navigation and mobile layout. Rebuild with `./check bundle` before testing single-file behaviour.
- Before pushing, run the affected checks and `./check prepush`. Reuse passing results for unchanged inputs. For changes to figures or their calculation, also run `./check static` with the relevant downloads in raw/ and investigate skips. CI lacks those downloads.
- Push when ready and review the diff while CI runs. Leave full cross-browser testing to CI unless reproducing a problem. Run the failing test directly or reproduce its shard as described in the README.
- Browser tests must use the browser fixture directly or through another fixture so both engines exercise them. Keep parameter IDs deterministic across runners. Write test builds to temporary directories.
- Bring the branch up to date with main and require passing checks on the latest revision before merging. Publishing is separate. After an authorised deployment, check the live homepage, a direct place link and search.
