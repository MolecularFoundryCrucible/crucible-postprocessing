"""RGA/TEY analysis of an ALS BL12.0.1.2 batch: one child dataset per measured sample."""

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from crucible.utils.identifiers import is_mfid

from ...common import sanitize_metadata
from ...context import PipelineError
from ...postprocessor import ChildDataset, Postprocessor
from . import batch

logger = logging.getLogger(__name__)

INSTRUMENT_ID = "als-bl12012"
INSTRUMENT_MFID = "0tby4fs3xxr97000f4bc4t8rhc"
MEASUREMENT = "automated_RGA_TEY_run"
BEAMLINE_TZ = ZoneInfo("America/Los_Angeles")


class RgaAnalysis(Postprocessor):
    name = "rga_analysis"
    description = "Postprocessing: analyze residual gas analyzer (RGA) data."

    def process(self) -> list[ChildDataset]:
        directory = str(self.extract(self.input_file(".zip"), "batch"))
        samples = self.parent_metadata.get("samples") or {}
        measured = validate_sample_files(samples, directory)
        logger.info("%d samples measured in this batch", len(measured))

        self.outgas_areas = {}
        children = []
        for spot, entry in samples.items():
            sample_name = entry.get("sample_name")
            if is_empty_spot(sample_name):
                continue
            if sample_name not in measured:
                logger.warning("[%s %s] no files in this batch, skipping", spot, sample_name)
                continue
            children.append(self.analyze(spot, entry, directory))
        return children

    def analyze(self, spot: str, entry: dict, directory: str) -> ChildDataset:
        sample_name = entry["sample_name"]
        sample_mfid = entry.get("sample_id") if is_mfid(entry.get("sample_id") or "") else None
        if not sample_mfid:
            logger.warning("[%s %s] no valid sample MFID, keyed by position and not linked", spot, sample_name)

        m = batch.process_sample(sample_name, directory=directory, overwrite=True)
        if m.outgas_area is not None and sample_mfid:
            self.outgas_areas[sample_mfid] = float(m.outgas_area)
        timestamp = first_scan_utc(m.metadata.get("t0"))

        return ChildDataset(
            key={"sample_mfid": sample_mfid} if sample_mfid else {"position": spot},
            dataset_name=f"RGATEY_{self.parent['dataset_name']}_{spot}_{sample_name}",
            measurement=MEASUREMENT,
            files=m.files,
            scientific_metadata=sanitize_metadata(m.metadata),
            fields={"data_type": MEASUREMENT, "instrument_id": INSTRUMENT_ID, "instrument_mfid": INSTRUMENT_MFID,
                    **({"timestamp": timestamp} if timestamp else {})},
            thumbnail=m.thumbnail,
            sample_mfid=sample_mfid,
            skip_ingestion=True,
        )

    def after_publish(self, child: ChildDataset, child_mfid: str) -> None:
        area = self.outgas_areas.get(child.sample_mfid)
        if area is not None:
            self.client.samples.update_scientific_metadata(child.sample_mfid, metadata={
                "outgas_area": area,
                "outgas_area_analysis_reference": f"dataset: {child_mfid}",
            })

    def legacy_key(self, record: dict) -> dict | None:
        samples = self.client.samples.list(dataset_mfid=record["unique_id"])
        return {"sample_mfid": samples[0]["unique_id"]} if samples else None


PIPELINE = RgaAnalysis


def is_empty_spot(sample_name) -> bool:
    return sample_name is None or str(sample_name).strip().lower() in ("", "nan", "none")


def validate_sample_files(samples: dict, directory: str) -> set[str]:
    """The names of the samples measured in this batch.

    Raises PipelineError unless every sample on the holder has either no files
    or exactly one TEY and one RGA file.
    """
    measured, invalid = set(), []
    for spot, entry in samples.items():
        sample_name = entry.get("sample_name")
        if is_empty_spot(sample_name):
            continue
        tey, rga = batch.match_sample_files(sample_name, directory)
        if len(tey) == 1 and len(rga) == 1:
            measured.add(sample_name)
        elif tey or rga:
            invalid.append(f"{spot} {sample_name}: {len(tey)} TEY, {len(rga)} RGA")
    if invalid:
        raise PipelineError("Expected exactly 1 TEY and 1 RGA file per sample, found: " + "; ".join(invalid))
    return measured


def first_scan_utc(t0) -> str | None:
    """The RGA's first scan time, recorded in Berkeley local time, as UTC ISO 8601."""
    for fmt in batch._TIME_FORMATS:
        try:
            local = datetime.strptime(str(t0), fmt).replace(tzinfo=BEAMLINE_TZ)
        except ValueError:
            continue
        return local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    logger.warning("Unrecognised first scan time %r, leaving the dataset timestamp unset", t0)
    return None
