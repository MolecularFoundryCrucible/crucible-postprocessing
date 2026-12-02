from pathlib import Path
from unittest.mock import MagicMock

import pytest

from crucible_postprocessing import RunContext

DATA = Path(__file__).parent / "data"


@pytest.fixture
def make_context(tmp_path):
    """A RunContext whose mocked client serves `records` by MFID and `files` by name.

    Add records to `ctx.client.records`, for example children an earlier run made.
    """

    def make(pipeline, parent, files, parameters=None):
        client = MagicMock()
        client.records = {parent["unique_id"]: parent}
        client.datasets.get.side_effect = lambda mfid, **kwargs: client.records[mfid]
        client.datasets.list_files.return_value = [{"filename": name} for name in files]
        client.datasets.list_children.side_effect = lambda mfid, **kwargs: [
            {"unique_id": r["unique_id"], "measurement": r.get("measurement")}
            for r in client.records.values() if r.get("parent") == mfid]

        def local_file(name):
            if name not in files:
                raise FileNotFoundError(name)
            return Path(files[name])

        work_dir = tmp_path / "work"
        work_dir.mkdir(exist_ok=True)
        return RunContext(run_id=7, dataset_mfid=parent["unique_id"], pipeline=pipeline, parameters=parameters or {},
                          requested_by=None, client=client, work_dir=work_dir, local_file=local_file)

    return make


def add_child(ctx, mfid, measurement, metadata):
    """Record a child of the run's dataset, as an earlier run left it."""
    ctx.client.records[mfid] = {"unique_id": mfid, "parent": ctx.dataset_mfid, "measurement": measurement,
                                "scientific_metadata": metadata}
