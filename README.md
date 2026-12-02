# crucible-postprocessing

Postprocessing pipelines for the [Crucible Data Platform](https://github.com/MolecularFoundryCrucible/crucible-api). Each pipeline reads a dataset and writes its results back through the API with [nano-crucible](https://github.com/MolecularFoundryCrucible/nano-crucible): new linked datasets, files, thumbnails and metadata.

This is a library. It never touches RabbitMQ: [crucible-worker](https://github.com/MolecularFoundryCrucible/crucible-ingestion-worker) takes runs from the queue, reports their status and calls the pipeline.

## Pipelines

| Pipeline | Extra | What it does |
|---|---|---|
| `rga_analysis` | `rga` | Analyzes an ALS BL12.0.1.2 RGA/TEY batch: one child dataset per sample, with background-corrected data, plots and the outgassing area. |
| `carrier_segmentation` | `carrier` | Cuts a 4x4 sample carrier photo into one image per well, each a dataset linked to its sample. |
| `insitu_aggregation` | `insitu` | Merges the in-situ spectra of each sample folder into a wavelength x time table with a 2D plot, one child dataset per sample. |

## Sizing

One worker Deployment runs one pipeline. Limits the old consumers ran with in production:

| Pipeline | CPU | Memory | Scratch disk | Grows with |
|---|---|---|---|---|
| `rga_analysis` | 2 | 4 GiB | 8 GiB | Samples in the batch zip; they run one at a time |
| `carrier_segmentation` | 2 (0.5 requested) | 4 GiB (2 requested) | 4 GiB | Photo resolution (about 6000x4000 today) |
| `insitu_aggregation` | 1 (the old consumer requested 8 for parallel samples; samples now run one at a time) | 8 GiB | 8 GiB | Spectra per sample folder |

## Install

```bash
pip install "crucible-postprocessing[rga]"      # one pipeline
pip install "crucible-postprocessing[all]"      # every pipeline
```

A pipeline whose extra is not installed is left out of `capabilities()`.

## Use

```python
from crucible_postprocessing import RunContext, capabilities, get_pipeline

capabilities()                  # [{"name": "rga_analysis", "description": "..."}, ...]
pipeline = get_pipeline("rga_analysis")
pipeline(RunContext(...))       # returns when done, raises on failure
```

[docs/pipelines.md](docs/pipelines.md) describes the run context and how to add a pipeline.

## Development

```bash
uv sync
uv run pytest
```

Releases: [docs/releasing.md](docs/releasing.md).
