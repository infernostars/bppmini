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
