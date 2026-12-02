# Changelog

Changes that affect users of the library and of crucible-worker. How to write entries and cut a release: [docs/releasing.md](docs/releasing.md).

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-02

First release: the `rga_analysis`, `carrier_segmentation` and `insitu_aggregation` pipelines for crucible-worker.

### Added

- `capabilities()`, `get_pipeline()`, `RunContext` and `PipelineError`, the interface crucible-worker calls.
- Pipelines declare their parameters as a pydantic `Parameters` model; `capabilities()` returns its JSON Schema as `parameters_schema`, and `SampleMfid` and `DatasetMfid` mark references the API checks.
- `insitu_aggregation` takes `sample_mfids`, the sample of each folder in the zip; folders left out are matched by sample name in the project.
- `Postprocessor` and `ChildDataset`, the base for pipelines; every output carries a `postprocessing` metadata block (`pipeline`, `parent_mfid`, `key`, `version`, `run_id`) that reruns match on.
- `rga_analysis` (extra `rga`), ported from rga-analysis-consumer.
- `carrier_segmentation` (extra `carrier`), ported from the carrier-segmentation consumer and cimseg.
- `insitu_aggregation` (extra `insitu`), ported from the insitu-aggregation consumer.

[Unreleased]: https://github.com/MolecularFoundryCrucible/crucible-postprocessing/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/MolecularFoundryCrucible/crucible-postprocessing/releases/tag/v0.1.0
