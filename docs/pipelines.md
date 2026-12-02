# Pipelines

A pipeline is a function `run(ctx: RunContext) -> None`. crucible-worker calls it for each run crucible-api queues (message `crucible.postprocessing.requested.v1`), after reporting the run as `running`.

## What the worker does around a run

1. `GET /postprocessing_runs/{run_id}`; a run that already finished is acknowledged and skipped.
2. `PATCH` the run to `running`, build a `RunContext` and call the pipeline.
3. When the pipeline returns, `PATCH` the run to `completed`.
4. When it raises, `PATCH` the run to `failed` with `str(error)` (cut to 4000 characters) and dead-letter the message.

The worker registers its pipeline from `capabilities()` (name, description, `parameters_schema`) with the API (`PUT /workers/{worker_id}`, kind `postprocessing`); `GET /pipelines` lists what workers registered. It looks pipelines up with `get_pipeline(name)`; `None` means the name is unknown or the pipeline's extra is not installed.

## The run context

| Field | Holds |
|---|---|
| `run_id` | The run, as in `/postprocessing_runs/{run_id}` |
| `dataset_mfid` | The dataset to process |
| `pipeline` | The pipeline's name |
| `parameters` | Parameters the API validated against the pipeline's schema |
| `requested_by` | The requester's `unique_id`, or `None` |
| `client` | An authenticated nano-crucible `CrucibleClient` |
| `work_dir` | An empty scratch directory the worker deletes after the run |
| `local_file(file_name)` | A readable local path for a file of the dataset, by its name in the dataset; raises `FileNotFoundError` |

## Writing a pipeline

A pipeline is a subclass of `Postprocessor` in `src/crucible_postprocessing/pipelines/<name>/__init__.py`, exported as `PIPELINE`:

```python
class MyAnalysis(Postprocessor):
    name = "my_analysis"                          # the API's pipeline name
    description = "Postprocessing: ..."           # the API's description

    def process(self) -> list[ChildDataset]:
        archive = self.input_file(".zip")         # a local copy of the dataset's file
        folder = self.extract(archive)
        ...                                       # the science, writing under self.output_dir()
        return [ChildDataset(key={"sample_mfid": ...}, dataset_name=..., measurement=..., files=[...])]


PIPELINE = MyAnalysis
```

`run()` loads the dataset into `self.parent`, calls `process()`, then publishes what it returns. `process()` never writes to Crucible; `publish()` does all the writing:

- Each output becomes a child dataset of the parent, linked to it and to `sample_mfid` when set, with its files, metadata, keywords and thumbnail.
- Its metadata gets a `postprocessing` block: `pipeline`, `parent_mfid`, `key`, `version` and `run_id`.
- A rerun finds the parent's child with the same `pipeline` and `key` and updates it in place instead of creating another. Build `key` from MFIDs or positions in the input, never from names users type.
- Every output is attempted; if any fail, the run fails listing them, and a rerun completes the rest.

### Parameters

A pipeline that takes parameters declares them as a pydantic model:

```python
class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold: float = 0.3
    sample_mfids: dict[str, SampleMfid] = {}       # a reference the API checks


class MyAnalysis(Postprocessor):
    Parameters = Parameters
```

- `capabilities()` sends its JSON Schema with the worker's registration; the API serves it in `GET /pipelines` and checks requests against it.
- `run()` validates `ctx.parameters` into `self.params`; invalid parameters fail the run with a readable error before anything is read.
- A parameter naming a record uses `SampleMfid` or `DatasetMfid` (alone, in lists or as map values). The API checks each is an MFID the requester can read; name it `*_mfid` or `*_mfids`.
- Change parameters only by adding fields with defaults: runs are checked against the schema registered when they were requested. A breaking change needs a new pipeline name.
- Without a `Parameters` model a pipeline accepts only `{}`.

### Hooks


- `after_publish(child, child_mfid)`: further writes once an output exists, such as a result on the sample's metadata.
- `legacy_key(record)`: the key of a child made before the `postprocessing` block existed, so reruns update it.

Rules:

- Check the input in `process()` and raise `PipelineError` with a short message for the user before returning anything.
- Read files with `self.input_file()` (or `ctx.local_file`); write under `self.output_dir()`.
- Do not report the run's status; the worker does. Do not share `self.client` across threads.

## Adding a pipeline

1. Write the subclass as above; put the science in modules beside `__init__.py`. Its name matches `^[a-z][a-z0-9_]{0,62}# Pipelines

A pipeline is a function `run(ctx: RunContext) -> None`. crucible-worker calls it for each run crucible-api queues (message `crucible.postprocessing.requested.v1`), after reporting the run as `running`.

## What the worker does around a run

1. `GET /postprocessing_runs/{run_id}`; a run that already finished is acknowledged and skipped.
2. `PATCH` the run to `running`, build a `RunContext` and call the pipeline.
3. When the pipeline returns, `PATCH` the run to `completed`.
4. When it raises, `PATCH` the run to `failed` with `str(error)` (cut to 4000 characters) and dead-letter the message.

The worker registers `capabilities()` with the API (`PUT /workers/{worker_id}`, kind `postprocessing`) and looks pipelines up with `get_pipeline(name)`; `None` means the name is unknown or the pipeline's extra is not installed.

## The run context

| Field | Holds |
|---|---|
| `run_id` | The run, as in `/postprocessing_runs/{run_id}` |
| `dataset_mfid` | The dataset to process |
| `pipeline` | The pipeline's name |
| `parameters` | Parameters the API validated against the pipeline's schema |
| `requested_by` | The requester's `unique_id`, or `None` |
| `client` | An authenticated nano-crucible `CrucibleClient` |
| `work_dir` | An empty scratch directory the worker deletes after the run |
| `local_file(file_name)` | A readable local path for a file of the dataset, by its name in the dataset; raises `FileNotFoundError` |

## Writing a pipeline

A pipeline is a subclass of `Postprocessor` in `src/crucible_postprocessing/pipelines/<name>/__init__.py`, exported as `PIPELINE`:

```python
class MyAnalysis(Postprocessor):
    name = "my_analysis"                          # the API's pipeline name
    description = "Postprocessing: ..."           # the API's description

    def process(self) -> list[ChildDataset]:
        archive = self.input_file(".zip")         # a local copy of the dataset's file
        folder = self.extract(archive)
        ...                                       # the science, writing under self.output_dir()
        return [ChildDataset(key={"sample_mfid": ...}, dataset_name=..., measurement=..., files=[...])]


PIPELINE = MyAnalysis
```

`run()` loads the dataset into `self.parent`, calls `process()`, then publishes what it returns. `process()` never writes to Crucible; `publish()` does all the writing:

- Each output becomes a child dataset of the parent, linked to it and to `sample_mfid` when set, with its files, metadata, keywords and thumbnail.
- Its metadata gets a `postprocessing` block: `pipeline`, `parent_mfid`, `key`, `version` and `run_id`.
- A rerun finds the parent's child with the same `pipeline` and `key` and updates it in place instead of creating another. Build `key` from MFIDs or positions in the input, never from names users type.
- Every output is attempted; if any fail, the run fails listing them, and a rerun completes the rest.

### Parameters

A pipeline that takes parameters declares them as a pydantic model:

```python
class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold: float = 0.3
    sample_mfids: dict[str, SampleMfid] = {}       # a reference the API checks


class MyAnalysis(Postprocessor):
    Parameters = Parameters
```

- `capabilities()` sends its JSON Schema with the worker's registration; the API serves it in `GET /pipelines` and checks requests against it.
- `run()` validates `ctx.parameters` into `self.params`; invalid parameters fail the run with a readable error before anything is read.
- A parameter naming a record uses `SampleMfid` or `DatasetMfid` (alone, in lists or as map values). The API checks each is an MFID the requester can read; name it `*_mfid` or `*_mfids`.
- Change parameters only by adding fields with defaults: runs are checked against the schema registered when they were requested. A breaking change needs a new pipeline name.
- Without a `Parameters` model a pipeline accepts only `{}`.

### Hooks


- `after_publish(child, child_mfid)`: further writes once an output exists, such as a result on the sample's metadata.
- `legacy_key(record)`: the key of a child made before the `postprocessing` block existed, so reruns update it.

Rules:

- Check the input in `process()` and raise `PipelineError` with a short message for the user before returning anything.
- Read files with `self.input_file()` (or `ctx.local_file`); write under `self.output_dir()`.
- Do not report the run's status; the worker does. Do not share `self.client` across threads.

## Adding a pipeline

; its description is what `GET /pipelines` shows.
2. Add its name to `PIPELINES` in `registry.py`.
3. Add an extra named after the pipeline in `pyproject.toml` with its third-party dependencies, add it to `all`, and run `uv lock`.
4. Add tests in `tests/test_<name>.py` with the `make_context` fixture and a small fixture file.
5. Add a line under `Unreleased` in `CHANGELOG.md` and a row to the README's tables.

crucible-api needs no change: it lists every pipeline a worker registered in the last 30 days. Running it needs a queue bound to the routing key (the name with `_` replaced by `-`) and a worker Deployment for it, which crucible-worker and mf-crucible-deploy add.
