"""Aggregate in-situ spectra per sample into a linked child dataset with a summary plot."""

import logging

from pydantic import BaseModel, ConfigDict, Field

from ...common import project_mfid, scientific_metadata
from ...context import PipelineError
from ...parameters import SampleMfid
from ...postprocessor import ChildDataset, Postprocessor
from . import aggregate

logger = logging.getLogger(__name__)


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample_mfids: dict[str, SampleMfid] = Field(
        default_factory=dict,
        description="Sample of each folder in the zip, by its name there (as in the output names, e.g. run_S1). "
                    "Folders left out are matched to the project's only sample of that name.")


class InsituAggregation(Postprocessor):
    name = "insitu_aggregation"
    description = "Postprocessing: aggregate in-situ spectra into a new linked dataset with a summary plot."
    Parameters = Parameters

    def process(self) -> list[ChildDataset]:
        measurement = self.parent.get("measurement") or ""
        # Sample names include the archive's top folder, as the names of earlier outputs do.
        root = self.extract(self.input_file(".zip"), "spectra", descend=False)
        folders = aggregate.sample_folders(str(root))
        if not folders:
            raise PipelineError(f"Dataset {self.ctx.dataset_mfid} has no spectra (.txt) in its zip")

        tables = {sample: aggregate.extract_sample(folder) for sample, folder in folders.items()}
        unreadable = sorted(sample for sample, df in tables.items() if df is None)
        if unreadable:
            raise PipelineError(f"No readable spectra for sample(s) {', '.join(unreadable)}")

        outdir = str(self.output_dir())
        children = []
        for sample, df in tables.items():
            files, plot = aggregate.write_sample(sample, df, measurement, outdir)
            children.append(ChildDataset(
                key={"folder": sample},
                dataset_name=f"{self.parent.get('dataset_name')} - {sample} - aggregated",
                measurement=f"aggregated {measurement} data",
                files=files,
                scientific_metadata={
                    "sample": sample,
                    "raw_parent_dataset_name": self.parent.get("dataset_name"),
                    "raw_parent_dataset_id": self.ctx.dataset_mfid,
                },
                fields={
                    "data_type": f"aggregated {measurement} csv files",
                    "data_format": "csv",
                    **{f: self.parent[f] for f in ("session_name", "timestamp") if self.parent.get(f)},
                },
                keywords=[f"aggregated {measurement}"],
                thumbnail=plot,
                thumbnail_name=f"{sample} 2D Plot",
                sample_mfid=self.params.sample_mfids.get(sample) or self.find_sample(sample),
                public=bool(self.parent.get("public")),
            ))
        return children

    def find_sample(self, name: str) -> str | None:
        """The parent project's only sample called `name`; the spectra carry no sample MFIDs."""
        samples = self.client.samples.list(sample_name=name, project_mfid=project_mfid(self.parent))
        if len(samples) == 1:
            return samples[0]["unique_id"]
        logger.warning("[%s] %d samples with this name in the project, not linking one", name, len(samples))
        return None

    def legacy_key(self, record: dict) -> dict | None:
        sample = scientific_metadata(record).get("sample")
        return {"folder": sample} if sample else None


PIPELINE = InsituAggregation
