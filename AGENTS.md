# crucible-postprocessing

Python library of postprocessing pipelines for the Crucible Data Platform. crucible-worker runs them; this repository never touches RabbitMQ, queues or deployment.

## Rules

- Changes reach `main` only through a pull request that the user merges. Never push or force-push `main`.
- Never run a pipeline against staging or production Crucible unless the user authorizes that run; pipelines create and update live records.
- crucible-api lists the pipelines workers register, with the name, description and parameters schema defined here. A name matches `^[a-z][a-z0-9_]{0,62}$` and never changes once released; its routing key is the name with `_` replaced by `-`.
- A pipeline subclasses `Postprocessor`: `process()` never writes to Crucible, `publish()` does all the writing.
- Output keys come from MFIDs or positions, never from names, so reruns update the same records.
- Each pipeline's third-party dependencies go in its own extra in `pyproject.toml`, and in `all`.
- A change users of the library or the worker can see gets one line under `Unreleased` in `CHANGELOG.md` ([docs/releasing.md](docs/releasing.md)).

## Where things are

| Path | Holds |
|---|---|
| `src/crucible_postprocessing/registry.py` | The pipeline list, `capabilities()`, `get_pipeline()` |
| `src/crucible_postprocessing/context.py` | `RunContext` and `PipelineError`, the interface with crucible-worker |
| `src/crucible_postprocessing/postprocessor.py` | `Postprocessor` and `ChildDataset`: input helpers, publishing, rerun matching |
| `src/crucible_postprocessing/common.py` | Record and file helpers |
| `src/crucible_postprocessing/pipelines/<name>/` | One pipeline: its `Postprocessor` subclass in `__init__.py`, science code beside it |
| `tests/` | Tests with a fake API client and small fixtures |
| `docs/` | The pipeline interface and the release process |
