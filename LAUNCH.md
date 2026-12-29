# Launch checklist (not before 2027-01-03)

1. Add the Pages deploy to the `probe` workflow (publish job only: `upload-pages-artifact`, then a separate
   `deploy` job with `pages: write` and `id-token: write`, one retry). Never on a job that compiles.
2. Enable Pages (`build_type: workflow`), run, check the page and `feed.xml` with curl.
3. README: remove "Work in progress", add the link.
4. Open the issues below, labelled `good first issue`.

## Good first issues

**Show the commit that was compiled in each row**
`scripts/site.py` links the example at the pinned commit but does not show it. Add the short SHA to each row,
linking to the commit. Add a test in `tests/test_report.py`.

**Add a text filter to the page**
A search box that hides rows whose repository or component names do not match. Plain JavaScript inside
`scripts/site.py`, usable at 390px wide. The page must still list everything with JavaScript off.

**Filter rows by status**
One checkbox per status present in the data. Same constraints as the text filter.

**Publish a CSV next to the page**
`scripts/site.py` writes `site/results.csv`: repo, components, status, old version, new version, date.
Escape cells that start with `=`, `+`, `-` or `@`.

**Let a row use a better example**
Some rows are "not conclusive" because the first example found is not a complete config. Add
`data/overrides.json` (`{"owner__repo": "path/to/example.yaml"}`), read by `scripts/collect.py`.
