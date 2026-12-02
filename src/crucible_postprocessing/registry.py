import importlib
from typing import Callable

from .context import RunContext
from .postprocessor import Postprocessor

# Each is a module under pipelines/ whose PIPELINE is its Postprocessor subclass.
# The API lists what workers register; a name matches ^[a-z][a-z0-9_]{0,62}$ and its
# routing key is the name with _ replaced by -.
PIPELINES = ("carrier_segmentation", "insitu_aggregation", "rga_analysis")


def _load(name: str) -> type[Postprocessor] | None:
    try:
        module = importlib.import_module(f"{__package__}.pipelines.{name}")
    except ModuleNotFoundError as error:
        # A missing third-party module means the pipeline's extra is not installed.
        if error.name and error.name.split(".")[0] == __package__:
            raise
        return None
    return module.PIPELINE


def capabilities() -> list[dict[str, str]]:
    """The installed pipelines, as the worker reports them in PUT /workers/{worker_id}."""
    return [{"name": cls.name, "description": cls.description, "parameters_schema": cls.parameters_schema()}
            for cls in (_load(name) for name in PIPELINES) if cls]


def get_pipeline(name: str) -> Callable[[RunContext], None] | None:
    """The pipeline called `name`, or None if it is unknown or its extra is not installed."""
    cls = _load(name) if name in PIPELINES else None
    return cls.execute if cls else None
