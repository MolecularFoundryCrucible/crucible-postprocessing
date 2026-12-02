from importlib.metadata import version

__version__ = version("crucible-postprocessing")

from .context import PipelineError, RunContext  # noqa: E402
from .parameters import DatasetMfid, SampleMfid  # noqa: E402
from .postprocessor import ChildDataset, Postprocessor  # noqa: E402
from .registry import capabilities, get_pipeline  # noqa: E402

__all__ = ["ChildDataset", "DatasetMfid", "PipelineError", "Postprocessor", "RunContext", "SampleMfid",
           "capabilities", "get_pipeline"]
