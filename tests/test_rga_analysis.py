import zipfile

import mfid
import pytest

from crucible_postprocessing import PipelineError
from crucible_postprocessing.pipelines.rga_analysis import RgaAnalysis

from conftest import add_child

PARENT = "0tparent00000000000000000a"
SAMPLE_A = mfid.mfid()[0]


def tey_file(open_s=60, close_s=120, end_s=200):
    rows = [f"{t}\t{1e-9 if open_s <= t < close_s else 1e-11}\t{int(open_s <= t < close_s)}"
            for t in range(end_s)]
    return "time\tsignal\tshutter\n" + "\n".join(rows) + "\n"


def rga_file(open_s=60, close_s=120, end_s=200, step=2):
    rows = []
    for t in range(0, end_s, step):
        burst = 5e-9 if open_s <= t < close_s else 0.0
        pressures = [1e-10 + burst * (mz == 5) for mz in range(1, 11)]
        rows.append(f"2026/11/03 10:{t // 60:02d}:{t % 60:02d}\t" + "\t".join(f"{p:.3e}" for p in pressures))
    return "header\ncolumns\n" + "\n".join(rows) + "\n"


@pytest.fixture
def context(make_context, tmp_path):
    def make(samples):
        zip_path = tmp_path / "batch.zip"
        with zipfile.ZipFile(zip_path, "w") as archive:
            for name in samples:
                archive.writestr(f"batch/{name}_TEY_DarkPD_0.1uA_PD_5.0uA_X_1_Y_2.txt", tey_file())
                archive.writestr(f"batch/{name}_RGA_histogram_scanspeed_5_finalmass_10.txt", rga_file())
        parent = {
            "unique_id": PARENT, "dataset_name": "run7", "project": {"unique_id": "0tproject"},
            "scientific_metadata": {"samples": {
                "A1": {"sample_name": "TF1", "sample_id": SAMPLE_A},
                "A2": {"sample_name": "TF2", "sample_id": None},
                "A3": {"sample_name": "nan"},
            }},
        }
        return make_context("rga_analysis", parent, {"batch.zip": zip_path})
    return make


def test_first_run_creates_one_child_per_measured_sample(context):
    ctx = context(["TF1", "TF2"])

    RgaAnalysis(ctx).run()

    calls = ctx.client.datasets.create.call_args_list
    created = [c.args[0] for c in calls]
    assert [d.dataset_name for d in created] == ["RGATEY_run7_A1_TF1", "RGATEY_run7_A2_TF2"]
    assert created[0].timestamp == "2026-11-03T18:00:00Z"  # 10:00 PST
    assert [c.kwargs["scientific_metadata"]["postprocessing"]["key"] for c in calls] == [
        {"sample_mfid": SAMPLE_A}, {"position": "A2"}]
    assert any(f.endswith("TF1_MS_t_bgsub.txt") for f in calls[0].kwargs["files"])
    ctx.client.datasets.link_sample.assert_called_once_with(created[0].unique_id, SAMPLE_A)
    area = ctx.client.samples.update_scientific_metadata.call_args.kwargs["metadata"]["outgas_area"]
    assert area == pytest.approx(2.94e-7, rel=0.02)


def test_rerun_finds_a_child_of_the_old_consumer_by_its_linked_sample(context):
    ctx = context(["TF1"])
    add_child(ctx, "0told", "automated_RGA_TEY_run", {"sample": "TF1"})
    ctx.client.samples.list.side_effect = lambda dataset_mfid: [{"unique_id": SAMPLE_A}] if dataset_mfid == "0told" else []

    RgaAnalysis(ctx).run()

    ctx.client.datasets.create.assert_not_called()
    assert {c.args[0] for c in ctx.client.datasets.add_file.call_args_list} == {"0told"}


def test_ambiguous_files_fail_before_anything_is_created(context):
    ctx = context(["TF1", "TF2"])
    with zipfile.ZipFile(ctx.local_file("batch.zip"), "a") as archive:
        archive.writestr("batch/TF2_TEY_DarkPD_0.2uA_PD_5.0uA_X_1_Y_2.txt", tey_file())

    with pytest.raises(PipelineError, match="A2 TF2: 2 TEY, 1 RGA"):
        RgaAnalysis(ctx).run()
    ctx.client.datasets.create.assert_not_called()


def test_dataset_without_zip_fails(make_context):
    ctx = make_context("rga_analysis", {"unique_id": PARENT}, {"notes.txt": "/nonexistent"})
    with pytest.raises(PipelineError, match="no .zip file"):
        RgaAnalysis(ctx).run()
