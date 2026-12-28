# tests

`test_*.py` covers the package, `framework/` the engines, `replay_fixtures/` holds the cases of `wayslate replay`, and `fixtures/` the saved data. Module tests are in `modules/*/tests`.

Run them from the repository root. Repeat the second command for `modules/knowledge/tests` and `modules/private-state/tests`:

```sh
python3 tools/dev/run_tests.py -s tests -s modules/knowledge/tests -s modules/private-state/tests -s modules/team/tests
python3 -m unittest discover -s tests -p "test_*.py"
PYTHONPATH=. python3 -m unittest discover -s modules/team/tests
```
