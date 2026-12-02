from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from crucible import CrucibleClient


@dataclass(frozen=True)
class RunContext:
    """One postprocessing run, as the worker hands it to a pipeline."""

    run_id: int
    dataset_mfid: str
    pipeline: str
    parameters: dict[str, Any]
    requested_by: str | None
    client: CrucibleClient
    work_dir: Path
    local_file: Callable[[str], Path]


class PipelineError(Exception):
    """A failure whose message is meant for the user who requested the run."""
