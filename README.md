# bppmini

`bppmini` is a CLI-first B++ minifier/compressor built on top of `bxengine` parsing/runtime behavior.

## Install

```bash
pip install bppmini
```

## CLI usage

```bash
bppmini -e '[CONCAT "hello" " world"]'
python -m bppmini.compress -e '[CONCAT "hello" " world"]'
```

### Modes

- `-m program` (default): full compression except stripping top-level outer whitespace.
- `-m library`: full compression including stripping top-level outer whitespace.

## Development

Run tests:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
```

## Release workflow

### Local build/check

```bash
python -m pip install -U build twine
python -m build
twine check dist/*
```

### Upload manually

```bash
twine upload dist/*
```

### GitHub Actions publish

This repo includes a PyPI publish workflow (`.github/workflows/publish.yml`) using trusted publishing.

Recommended release flow:

1. Bump `version` in `pyproject.toml`.
2. Commit and create a tag like `v0.1.1`.
3. Push tag.
4. Publish workflow builds and uploads to PyPI.

## Notes

This project is structured as a tool package with a console entry point (`bppmini`).
