# Developing Open Liverpool

Use Python 3.12 or newer and a POSIX shell. Set up the primary checkout once.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt ruff==0.17.8
.venv/bin/playwright install chromium
```

## Working on a change

1. Run `./check status` to fetch branches and see work in progress. Start a focused branch with `git worktree add -b my-change ../my-change origin/main`. Work in the new directory. Status lists overlapping branches, summarising by file when more than five overlap. Use `./check status --all` to see every branch before editing. Check the open pull requests for related work too.
2. Run `./check changed` for focused checks against the last fetched main, including uncommitted and new files. It combines smoke checks with tests selected by filename. Add a specific pytest test when a change crosses features. Use `./check smoke` for a quick browser check.
3. Run `./check prepush` for the final diff. It refreshes status, stops if main moved, checks formatting and runs the focused checks. Prettier runs locally when npx is installed and always in CI. Avoid repeating unchanged checks.
4. Open a pull request and review the diff while GitHub runs the tests. Update from main before merging and wait for the latest revision to pass. Merging publishes the site.

## Worktrees and data

Checks reuse the primary checkout’s virtual environment when requirements match. Run `./check setup` to link it before using pytest directly. Playwright reuses its user cache. To change dependencies, remove only the worktree’s symlink with `unlink .venv` and create a private environment.

Run `./check data` before editing downloads. It copies the primary checkout’s current raw files once, leaving existing downloads alone. Refresh stale inputs using [the data guide](docs/data.md). Rebuild only affected datasets. Changes to data or its generators automatically run `./check static` as part of focused checks. Check skips carefully because GitHub lacks the source downloads.

## Reproducing failures

Use `.venv/bin/python -m pytest tests/test_food.py -x` to stop on the first failure. Use `./check bundle` before direct single-file tests. For a full local run use `./check full`. Install Firefox with Playwright before reproducing a job such as `BROWSER=firefox ./check browser 2/3`.

CI runs browser-independent checks once and splits browser tests across Chromium and Firefox. Use the browser fixture directly or indirectly, deterministic parameter IDs and temporary build directories. The `required` job checks all results. Only documentation changes can skip the test groups.
