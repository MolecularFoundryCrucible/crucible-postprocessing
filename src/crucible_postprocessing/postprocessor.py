import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import mfid
from crucible.models import Dataset
from pydantic import BaseModel, ConfigDict, ValidationError

from . import __version__
from .common import extract_zip, instrument_mfid, owner_ref, project_mfid, scientific_metadata
from .context import PipelineError, RunContext

logger = logging.getLogger(__name__)

# Fields PATCH /datasets/{dataset_mfid} accepts; the instrument, project and owner are set at creation only.
UPDATABLE_FIELDS = {"dataset_name", "measurement", "data_type", "data_format", "session_name", "timestamp"}


@dataclass
class ChildDataset:
    """One output of a run: a dataset derived from the parent, linked to it.

    `key` identifies the output among the parent's children across reruns; build it
    from MFIDs or positions in the input, never from names users type.
    """

    key: dict[str, Any]
    dataset_name: str
    measurement: str
    files: list[str | Path]
    scientific_metadata: dict = field(default_factory=dict)
    fields: dict = field(default_factory=dict)
    keywords: list[str] = field(default_factory=list)
    thumbnail: str | Path | None = None
    thumbnail_name: str | None = None
    sample_mfid: str | None = None
    ingestor: str | None = None
    skip_ingestion: bool = False
    public: bool = False

    @property
    def label(self) -> str:
        return ", ".join(f"{k}={v}" for k, v in self.key.items())


class NoParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _key_id(key: dict) -> str:
    return json.dumps(key, sort_keys=True)


class Postprocessor:
    """A pipeline. Subclasses set `name` and `description` and implement `process`.

    `process` reads the input and returns the outputs without writing to Crucible;
    `publish` then creates them, or updates the ones an earlier run made.
    """

    name: ClassVar[str]
    description: ClassVar[str]
    # Its JSON Schema is registered with the API, which checks requests against it.
    # Change it only by adding fields with defaults; a breaking change needs a new pipeline name.
    Parameters: ClassVar[type[BaseModel]] = NoParameters

    def __init__(self, ctx: RunContext):
        self.ctx = ctx
        self.client = ctx.client
        self.parent: dict = {}
        self.params = self.Parameters()

    @classmethod
    def execute(cls, ctx: RunContext) -> None:
        """Run the pipeline for one run; this is what get_pipeline returns."""
        cls(ctx).run()

    @classmethod
    def parameters_schema(cls) -> dict:
        return cls.Parameters.model_json_schema()

    def run(self) -> None:
        try:
            self.params = self.Parameters.model_validate(self.ctx.parameters or {})
        except ValidationError as error:
            problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'parameters'}: {e['msg']}" for e in error.errors())
            raise PipelineError(f"Invalid parameters: {problems}") from error
        self.parent = self.client.datasets.get(self.ctx.dataset_mfid, include_metadata=True)
        self.publish(self.process())

    # -- to implement ------------------------------------------------------

    def process(self) -> list[ChildDataset]:
        """The outputs for `self.parent`. Raise PipelineError before returning if the input is wrong."""
        raise NotImplementedError

    def after_publish(self, child: ChildDataset, child_mfid: str) -> None:
        """Called after each output is published, for further updates such as the sample's metadata."""

    def legacy_key(self, record: dict) -> dict | None:
        """The key of a child made before the `postprocessing` metadata existed, or None."""
        return None

    # -- input helpers -----------------------------------------------------

    @property
    def parent_metadata(self) -> dict:
        return scientific_metadata(self.parent)

    def input_file(self, *suffixes: str, prefer: str | None = None, exclude: str | None = None) -> Path:
        """A local copy of the parent's first file ending in one of `suffixes`.

        Names containing `prefer` come first; names containing `exclude` are skipped.
        """
        names = [name for name in (f.get("filename", "") for f in self.client.datasets.list_files(self.ctx.dataset_mfid))
                 if name.lower().endswith(tuple(s.lower() for s in suffixes))
                 and not (exclude and exclude in name.lower())]
        if not names:
            raise PipelineError(f"Dataset {self.ctx.dataset_mfid} has no {' or '.join(suffixes)} file")
        preferred = [n for n in names if prefer and prefer in n.lower()]
        chosen = (preferred or names)[0]
        if len(names) > 1:
            logger.info("Dataset %s has %d candidate files, using %s", self.ctx.dataset_mfid, len(names), chosen)
        return self.ctx.local_file(chosen)

    def extract(self, archive: Path, folder: str = "input", descend: bool = True) -> Path:
        return extract_zip(archive, self.ctx.work_dir / folder, descend)

    def output_dir(self, folder: str = "output") -> Path:
        path = self.ctx.work_dir / folder
        path.mkdir(parents=True, exist_ok=True)
        return path

    # -- publishing --------------------------------------------------------

    def existing_children(self, children: list[ChildDataset]) -> dict[str, str]:
        """Key to MFID of the parent's children an earlier run of this pipeline made."""
        measurements = {child.measurement for child in children}
        found = {}
        for summary in self.client.datasets.list_children(self.ctx.dataset_mfid, limit=None):
            if summary.get("measurement") not in measurements:
                continue
            record = self.client.datasets.get(summary["unique_id"], include_metadata=True)
            stamp = scientific_metadata(record).get("postprocessing") or {}
            key = stamp.get("key") if stamp.get("pipeline") == self.name else self.legacy_key(record)
            if key is not None:
                found[_key_id(key)] = summary["unique_id"]
        return found

    def publish(self, children: list[ChildDataset]) -> None:
        if not children:
            logger.info("No outputs for %s", self.ctx.dataset_mfid)
            return
        existing = self.existing_children(children)
        failed = []
        for child in children:
            try:
                child_mfid = self.publish_child(child, existing.get(_key_id(child.key)))
                self.after_publish(child, child_mfid)
            except Exception:
                logger.exception("Could not publish %s", child.label)
                failed.append(child.label)
        if failed:
            raise PipelineError(f"Could not publish {len(failed)} of {len(children)} outputs: {'; '.join(failed)}")

    def publish_child(self, child: ChildDataset, existing_mfid: str | None) -> str:
        metadata = {**child.scientific_metadata, "postprocessing": self.stamp(child)}
        files = [str(path) for path in child.files]
        fields = {"dataset_name": child.dataset_name, "measurement": child.measurement, **child.fields}

        if existing_mfid:
            child_mfid = existing_mfid
            self.client.datasets.update(child_mfid, **{k: v for k, v in fields.items() if k in UPDATABLE_FIELDS})
            self.client.datasets.update_scientific_metadata(child_mfid, metadata)
            for keyword in child.keywords:
                self.client.datasets.add_keyword(child_mfid, keyword)
            for path in files:
                self.client.datasets.add_file(child_mfid, path, ingestion_class=child.ingestor,
                                              skip_ingestion=child.skip_ingestion, replace=True)
            logger.info("%s: updated %s", child.label, child_mfid)
        else:
            child_mfid = mfid.mfid()[0]
            fields.setdefault("instrument_mfid", instrument_mfid(self.parent))
            dataset = Dataset(unique_id=child_mfid, project_mfid=project_mfid(self.parent),
                              owner=owner_ref(self.parent), public=child.public, **fields)
            self.client.datasets.create(dataset, files=files, scientific_metadata=metadata, keywords=child.keywords,
                                        ingestor=child.ingestor, skip_ingestion=child.skip_ingestion)
            logger.info("%s: created %s", child.label, child_mfid)

        # Both links are idempotent, so a rerun also repairs links a failed run left out.
        self.client.datasets.link(self.ctx.dataset_mfid, child_mfid)
        if child.sample_mfid:
            self.client.datasets.link_sample(child_mfid, child.sample_mfid)
        if child.thumbnail:
            self.put_thumbnail(child_mfid, child, replace=bool(existing_mfid))
        return child_mfid

    def stamp(self, child: ChildDataset) -> dict:
        return {"pipeline": self.name, "parent_mfid": self.ctx.dataset_mfid, "key": child.key,
                "version": __version__, "run_id": self.ctx.run_id}

    def put_thumbnail(self, child_mfid: str, child: ChildDataset, replace: bool) -> None:
        name = child.thumbnail_name or os.path.basename(child.thumbnail)
        try:
            if replace:
                for thumbnail in self.client.datasets.get_thumbnails(child_mfid) or []:
                    if thumbnail.get("thumbnail_name") == name and thumbnail.get("id") is not None:
                        self.client.datasets.update_thumbnail(child_mfid, thumbnail["id"],
                                                              image=str(child.thumbnail), thumbnail_name=name)
                        return
            self.client.datasets.add_thumbnail(child_mfid, str(child.thumbnail), thumbnail_name=name)
        except Exception as error:
            logger.warning("%s: thumbnail not uploaded: %s", child.label, error)
