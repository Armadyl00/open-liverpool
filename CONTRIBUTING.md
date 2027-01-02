# Developing Open Liverpool

Use Python 3.12 or newer and a POSIX shell. Set up the primary checkout once.

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt ruff==0.17.8
.venv/bin/playwright install chromium
```

## Working on a change

1. Run `./check status` to fetch branches and see active work in linked worktrees, sibling clones with the same origin, and remote branches. Start a focused branch with `git worktree add -b my-change ../my-change origin/main`. Work in the new directory. Status lists overlapping files and shows more detail with `--all`. Git history filters merged changes. An authenticated `gh` also identifies squash-merged pull requests.
2. Run `./check changed` for focused checks against the last fetched main, including uncommitted and new files. Application changes use smoke checks and tests associated with the affected files. For an edited test module, it runs the changed test functions by pytest node ID, including all their parameter cases. New modules and edits to shared code in a module run that whole module. Use `./check smoke` for a quick browser check.
3. Run `./check prepush` for the final diff. It refreshes status, stops if main moved, checks formatting and runs the focused checks. Prettier runs locally when npx is installed and always in CI.
4. Open a pull request and review the diff while GitHub runs the tests. Update from main before merging and wait for the latest revision to pass. Merging publishes the site.

## Worktrees and data

Checks reuse the primary checkout’s virtual environment when requirements match. Run `./check setup` to link it before using pytest directly. Playwright reuses its user cache. To change dependencies, remove only the worktree’s symlink with `unlink .venv` and create a private environment.

Local `./check` commands reuse complete passing pytest runs for matching files, arguments and environments. The cache lives under `${XDG_CACHE_HOME:-$HOME/.cache}/open-liverpool` and can be shared across worktrees using the same virtual environment. Entries are eligible for reuse for 14 days. Use `CHECK_FRESH=1 ./check changed` to rerun tests. Runs with failures or skips are checked again on the next invocation.

Run `./check data` before editing downloads. It copies the primary checkout’s current raw files once, leaving existing downloads alone. Refresh stale inputs using [the data guide](docs/data.md). Rebuild only affected datasets. Changes to data or its generators automatically run `./check static` as part of focused checks. Check skips carefully because GitHub lacks the source downloads.

## Reproducing failures

Use `.venv/bin/python -m pytest tests/test_food.py -x` to stop on the first failure. Use `./check bundle` before direct single-file tests. For a full local run use `./check full`. Install Firefox with Playwright before reproducing a job such as `BROWSER=firefox ./check browser 2/3`.

CI runs browser-independent checks once and splits browser tests across Chromium and Firefox. Use the browser fixture directly or indirectly, deterministic parameter IDs and temporary build directories. The `required` job checks all results. Only documentation changes can skip the test groups.

### Reviewing generated figures

For changes to either borough’s core, facts, food directory/location data, street sale figures, search mappings, GP appointment assets, neighbourhood indicators or other published source assets (including bus, deprivation domains, EPC, school attendance, fly-tipping, shared street cohorts, HPI and Winter Fuel Payment), run
`python tests/snapshot.py origin/main --report`. Review the affected metrics and
geographical codes against the source. The digest covers both old and new values.
Investigate unexpected differences before recording the reviewed report as
the `changes` object in `tests/source-audit.json`. Include `source` (official URL),
`vintage` (release), `sha256` (input digest), and `tests` (a list of pytest functions such
as `tests/test_roads.py::test_published_road_users`). Supply independent expected
values from the source so these tests can run without private downloads.

Run `python tests/snapshot.py origin/main` to check the evidence. The required
static job repeats this against the merge commit’s first parent. A changed
value, missing field or skipped evidence test fails the check. Recheck against
current main after integrating other data changes. This check covers core, facts,
the food directory, locations, street food counts and street sales (matched
transactions, median price, standard-sale count and flat/address flags). Street
sale records are tied to the row, name and area codes they describe. The GP appointment
asset is bound by its exact bytes, and neighbourhood indicators by area code,
school URN and borough-level fields. The separate bus summary and postcode assets are bound by exact bytes and a pinned source verification test. Shared and borough-level source assets are bound by their content, including source metadata and published rows. It does not
establish the validity of the source or replace a rebuild.

Area, ward and postcode positions are foreign keys. Keep their order stable.
The report always compares the resolved ward of each area, postcode destinations
and street area indices by geographical code, even if the core order is unchanged.
It also compares the postcode sequence used by the points and flood-risk assets.
A postcode can legitimately have a ward different from the area's default ward;
this exact override is preserved, not inferred from an area summary. Review
changed destinations against the source, and include evidence for all dependent
assets before approving position changes.
