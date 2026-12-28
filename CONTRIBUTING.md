# Contributing

Issues and pull requests welcome. This checker reads public signals
only: no admin data, no checkout completion, no score without
evidence. Blocked (401/403/429) and unverified checks stay excluded
from the denominator; never turn a bot wall into a failing grade.

Before opening a pull request, run:

```bash
pip install .
python -m unittest discover -s tests -v
shopify-agentic-readiness --demo
```

Add a test for every check or weighting change, and date any
third-party claim you cite. Example data stays fictional.
