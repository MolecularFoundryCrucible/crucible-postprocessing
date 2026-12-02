"""Cut a sample carrier photo into one image per well, each a dataset linked to its sample."""

import logging

from skimage import io
from skimage.util import img_as_ubyte

from ...common import scientific_metadata
from ...context import PipelineError
from ...postprocessor import ChildDataset, Postprocessor
from . import segment

logger = logging.getLogger(__name__)

MEASUREMENT = "sample well image"
KEYWORD = "sample image"
INGESTOR = "ImageIngestor"
IMAGE_EXTENSIONS = (".jpeg", ".jpg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp", ".heif", ".heic")
COPIED_FIELDS = ("session_name", "timestamp")


class CarrierSegmentation(Postprocessor):
    name = "carrier_segmentation"
    description = "Postprocessing: segment a sample-carrier photo into one image per sample position."

    def process(self) -> list[ChildDataset]:
        positions = self.parent_metadata.get("sample_positions") or {}
        if not positions:
            raise PipelineError(f"Dataset {self.ctx.dataset_mfid} has no sample_positions in its scientific metadata")

        image = self.input_file(*IMAGE_EXTENSIONS, prefer="corrected", exclude="thumbnail")
        try:
            segments, _, _ = segment.carrier2samples(image, rotate=True)
        except ValueError as error:
            raise PipelineError(f"Could not segment the carrier image: {error}") from error

        outdir = self.output_dir()
        children = []
        for well, value in positions.items():
            sample_mfid = value.get("sample_uuid") if isinstance(value, dict) else value
            if not sample_mfid:
                logger.info("%s has no sample, skipping", well)
                continue
            if well not in segments:
                logger.warning("No segment for well %s, skipping", well)
                continue
            sample = self.client.samples.get(sample_mfid)
            if not sample or "sample_name" not in sample:
                logger.warning("Sample %s of well %s not found, skipping", sample_mfid, well)
                continue

            path = outdir / f"{self.ctx.dataset_mfid}_{well}.png"
            io.imsave(path, img_as_ubyte(segments[well]["segment"]), check_contrast=False)
            children.append(ChildDataset(
                key={"sample_mfid": sample_mfid, "well": well},
                dataset_name=f"sample well image | {sample['sample_name']}",
                measurement=MEASUREMENT,
                files=[path],
                scientific_metadata={
                    "sample_position": well,
                    "carrier_image_mfid": self.ctx.dataset_mfid,
                    "sample_name": sample["sample_name"],
                    "sample_mfid": sample_mfid,
                },
                fields={f: self.parent[f] for f in COPIED_FIELDS if self.parent.get(f) is not None},
                keywords=[KEYWORD],
                sample_mfid=sample_mfid,
                ingestor=INGESTOR,
                public=bool(self.parent.get("public")),
            ))
        return children

    def legacy_key(self, record: dict) -> dict | None:
        metadata = scientific_metadata(record)
        if (metadata.get("carrier_image_mfid") == self.ctx.dataset_mfid
                and metadata.get("sample_position") and metadata.get("sample_mfid")):
            return {"sample_mfid": metadata["sample_mfid"], "well": metadata["sample_position"]}
        return None


PIPELINE = CarrierSegmentation
