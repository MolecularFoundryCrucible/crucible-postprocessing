"""Types for pipeline parameters that refer to Crucible records.

The API reads the `x-crucible-record` annotation in a pipeline's parameters schema
and checks, when a run is requested, that each such value is an MFID the requester can read.
"""

from typing import Annotated

from crucible.utils.identifiers import is_mfid
from pydantic import AfterValidator, Field


def _mfid(value: str) -> str:
    if not is_mfid(value):
        raise ValueError(f"{value!r} is not an MFID")
    return value


def record_reference(record: str):
    return Annotated[str, AfterValidator(_mfid), Field(json_schema_extra={"x-crucible-record": record, "format": "mfid"})]


DatasetMfid = record_reference("dataset")
SampleMfid = record_reference("sample")
