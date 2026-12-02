import mfid
import pytest
from skimage import io

from crucible_postprocessing import PipelineError
from crucible_postprocessing.pipelines.carrier_segmentation import CarrierSegmentation

from conftest import DATA, add_child

PARENT = "0tcarrier0000000000000000a"
SAMPLE_A1, SAMPLE_B2 = mfid.mfid()[0], mfid.mfid()[0]


@pytest.fixture
def context(make_context):
    parent = {
        "unique_id": PARENT, "public": True, "session_name": "s1",
        "scientific_metadata": {"sample_positions": {"A1": SAMPLE_A1, "B2": {"sample_uuid": SAMPLE_B2}, "C3": None}},
    }
    ctx = make_context("carrier_segmentation", parent, {"carrier.jpg": DATA / "carrier.jpg"})
    ctx.client.samples.get.side_effect = lambda mfid: {"sample_name": f"name-{mfid[:4]}"}
    return ctx


def test_each_occupied_well_becomes_an_image_of_its_sample(context):
    add_child(context, "0told", "sample well image",
              {"carrier_image_mfid": PARENT, "sample_position": "B2", "sample_mfid": SAMPLE_B2})

    CarrierSegmentation(context).run()

    (call,) = context.client.datasets.create.call_args_list
    assert call.kwargs["scientific_metadata"]["sample_position"] == "A1"
    assert (call.args[0].session_name, call.args[0].public) == ("s1", True)
    assert io.imread(call.kwargs["files"][0]).shape[:2] == (683, 681)
    context.client.datasets.link_sample.assert_any_call(call.args[0].unique_id, SAMPLE_A1)
    assert context.client.datasets.update.call_args.args[0] == "0told"


def test_carrier_without_sample_positions_fails(context):
    context.client.records[PARENT]["scientific_metadata"] = {}
    with pytest.raises(PipelineError, match="sample_positions"):
        CarrierSegmentation(context).run()
