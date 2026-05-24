#!/usr/bin/env bash
set -euo pipefail

TARGET_REPO="${1:-pypi}" # pypi | testpypi

python -m pip install --upgrade build twine
python -m unittest discover -s tests -p 'test_*.py' -v
python -m build
python -m twine check dist/*

if [[ "$TARGET_REPO" == "testpypi" ]]; then
  python -m twine upload --repository testpypi dist/*
else
  python -m twine upload dist/*
fi
