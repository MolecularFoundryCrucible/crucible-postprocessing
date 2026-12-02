import pytest

from crucible_postprocessing import ChildDataset, PipelineError, Postprocessor

from conftest import add_child

PARENT = {"unique_id": "0tparent", "project": {"unique_id": "0tproject"}, "owner": {"unique_id": "0towner"},
          "instrument": {"unique_id": "0tinstrument"}}


class Doubler(Postprocessor):
    name = "doubler"
    description = "Test pipeline."

    def process(self):
        return [ChildDataset(key={"sample_mfid": s}, dataset_name=f"double {s}", measurement="doubled",
                             files=[f"/tmp/{s}.txt"], fields={"instrument_mfid": "0tother", "data_type": "x"},
                             sample_mfid=s) for s in ("0ts1", "0ts2")]

    def legacy_key(self, record):
        old = record["scientific_metadata"].get("old_sample")
        return {"sample_mfid": old} if old else None


@pytest.fixture
def ctx(make_context):
    return make_context("doubler", dict(PARENT), {})


def created(ctx):
    return {c.args[0].dataset_name: c for c in ctx.client.datasets.create.call_args_list}


def test_first_run_creates_stamped_children_linked_to_parent_and_sample(ctx):
    Doubler(ctx).run()

    call = created(ctx)["double 0ts1"]
    dataset = call.args[0]
    assert (dataset.project_mfid, dataset.owner, dataset.instrument_mfid) == ("0tproject", "0towner", "0tother")
    stamp = call.kwargs["scientific_metadata"]["postprocessing"]
    assert stamp | {"version": None} == {"pipeline": "doubler", "parent_mfid": "0tparent",
                                         "key": {"sample_mfid": "0ts1"}, "version": None, "run_id": 7}
    ctx.client.datasets.link.assert_any_call("0tparent", dataset.unique_id)
    ctx.client.datasets.link_sample.assert_any_call(dataset.unique_id, "0ts1")


def test_rerun_updates_children_matched_by_stamp_or_legacy_key(ctx):
    add_child(ctx, "0tnew", "doubled", {"postprocessing": {"pipeline": "doubler", "key": {"sample_mfid": "0ts1"}}})
    add_child(ctx, "0told", "doubled", {"old_sample": "0ts2"})
    add_child(ctx, "0tother", "doubled", {"postprocessing": {"pipeline": "another", "key": {"sample_mfid": "0ts1"}}})

    Doubler(ctx).run()

    ctx.client.datasets.create.assert_not_called()
    assert {c.args[0] for c in ctx.client.datasets.update.call_args_list} == {"0tnew", "0told"}
    assert set(ctx.client.datasets.update.call_args.kwargs) == {"dataset_name", "measurement", "data_type"}
    assert all(c.kwargs["replace"] for c in ctx.client.datasets.add_file.call_args_list)


def test_unknown_parameters_fail_before_anything_is_read(make_context):
    ctx = make_context("doubler", dict(PARENT), {}, parameters={"threshold": 3})
    with pytest.raises(PipelineError, match="Invalid parameters: threshold: Extra inputs are not permitted"):
        Doubler(ctx).run()
    ctx.client.datasets.get.assert_not_called()


def test_a_failed_output_does_not_stop_the_others(ctx):
    ctx.client.datasets.create.side_effect = [RuntimeError("boom"), {}]

    with pytest.raises(PipelineError, match="1 of 2 outputs: sample_mfid=0ts1"):
        Doubler(ctx).run()
    assert ctx.client.datasets.create.call_count == 2
