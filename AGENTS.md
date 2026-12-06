# Working on Switchback Lab

- Setup: `make setup` (Python 3.13 venv, pinned requirements; pins are versions published at least 7 days before install).
- Full pipeline: `make all` (= `python run_all.py`, about 1.5 h on an M3); resume with `python run_all.py --from N` (step numbers in run_all.py).
- Tests: `make test` (simulator and estimator unit tests, about 6 s).
- Site: never edit `docs/index.html` or `README.md` by hand. Edit `docs/_template.html` and `src/README.template.md`; numbers are `{{tokens}}` filled by `src/export_site.py` from the pipeline outputs. Then `make site`.
- Publish: main holds code; gh-pages holds the contents of docs/ (minus `_template.html`) plus `.nojekyll`.
- TLC CDN: one sequential download per month. Many parallel DuckDB range requests trigger a CloudFront 403 block for several minutes (DECISIONS.md D3b).
- Log every methodological decision in DECISIONS.md with a date.
