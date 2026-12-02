import zipfile

import mfid
import pytest

from crucible_postprocessing import PipelineError
from crucible_postprocessing.pipelines.insitu_aggregation import InsituAggregation

from conftest import add_child

PARENT = "0tinsitu00000000000000000a"
SAMPLE_S1 = mfid.mfid()[0]
HEADER = "".join(f"header {i}\n" for i in range(30))


def spectrum(scale):
    return HEADER + "".join(f"{wl}\t{scale * (wl - 399)}\n" for wl in range(400, 410))


@pytest.fixture
def context(make_context, tmp_path):
    zip_path = tmp_path / "run.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for i, stamp in enumerate(("10-00-00-000000", "10-00-01-500000", "10-00-03-000000")):
            archive.writestr(f"run/S1/spec_{stamp}.txt", spectrum(i + 1))
            archive.writestr(f"run/S2/spec_{stamp}.txt", spectrum(i + 2))
    parent = {"unique_id": PARENT, "dataset_name": "PL run", "measurement": "In Situ PL",
              "project": {"unique_id": "0tproject"}, "timestamp": "2026-11-03T18:00:00Z"}
    ctx = make_context("insitu_aggregation", parent, {"run.zip": zip_path}, parameters={"sample_mfids": {"run_S1": SAMPLE_S1}})
    ctx.client.samples.list.return_value = [{"unique_id": "0tsample"}]
    return ctx


def test_each_sample_folder_becomes_an_aggregated_child(context):
    add_child(context, "0told", "aggregated In Situ PL data", {"sample": "run_S2"})

    InsituAggregation(context).run()

    (call,) = context.client.datasets.create.call_args_list
    child = call.args[0]
    assert child.dataset_name == "PL run - run_S1 - aggregated"
    assert (child.measurement, child.timestamp) == ("aggregated In Situ PL data", "2026-11-03T18:00:00Z")
    assert sorted(p.rsplit("/", 1)[1] for p in call.kwargs["files"]) == [
        "run_S1_2D_Plot.png", "run_S1_array.csv", "run_S1_dataframe.csv", "run_S1_time_array.csv", "run_S1_wl_array.csv"]
    times = open(next(p for p in call.kwargs["files"] if p.endswith("_time_array.csv"))).read().split()
    assert times == ["0.0", "1.5", "3.0"]
    context.client.datasets.link_sample.assert_any_call(child.unique_id, SAMPLE_S1)
    context.client.samples.list.assert_called_once_with(sample_name="run_S2", project_mfid="0tproject")
    assert context.client.datasets.update.call_args.args[0] == "0told"


def test_zip_without_spectra_fails(make_context, tmp_path):
    zip_path = tmp_path / "empty.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("empty/readme.md", "nothing")
    ctx = make_context("insitu_aggregation", {"unique_id": PARENT, "measurement": "In Situ PL"}, {"empty.zip": zip_path})
    with pytest.raises(PipelineError, match="no spectra"):
        InsituAggregation(ctx).run()
