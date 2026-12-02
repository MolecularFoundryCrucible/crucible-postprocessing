import builtins
import re
import sys

from crucible_postprocessing import capabilities, get_pipeline


def test_capabilities_list_installed_pipelines_by_api_name():
    assert {c["name"] for c in capabilities()} == {"carrier_segmentation", "insitu_aggregation", "rga_analysis"}
    assert all(re.fullmatch(r"[a-z][a-z0-9_]{0,62}", c["name"]) and c["description"] for c in capabilities())
    assert get_pipeline("rga_analysis") is not None
    assert get_pipeline("unknown") is None


def test_capabilities_carry_parameter_schemas_with_record_references():
    schemas = {c["name"]: c["parameters_schema"] for c in capabilities()}
    assert schemas["rga_analysis"]["additionalProperties"] is False
    folder_sample = schemas["insitu_aggregation"]["properties"]["sample_mfids"]["additionalProperties"]
    assert folder_sample == {"type": "string", "format": "mfid", "x-crucible-record": "sample"}


def test_parameter_schemas_avoid_keywords_the_api_refuses():
    refused = {"pattern", "patternProperties", "if", "then", "else", "contains", "$anchor", "$id", "$dynamicRef"}

    def keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                yield from keys(value)
        elif isinstance(node, list):
            for value in node:
                yield from keys(value)

    for capability in capabilities():
        assert not refused & set(keys(capability["parameters_schema"])), capability["name"]


def test_pipeline_without_its_extra_is_left_out(monkeypatch):
    real_import = builtins.__import__

    def no_skimage(name, *args, **kwargs):
        if name.split(".")[0] == "skimage":
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return real_import(name, *args, **kwargs)

    for module in [m for m in sys.modules if m.startswith("crucible_postprocessing.pipelines.carrier_segmentation")]:
        monkeypatch.delitem(sys.modules, module)
    monkeypatch.setattr(builtins, "__import__", no_skimage)

    assert [c["name"] for c in capabilities()] == ["insitu_aggregation", "rga_analysis"]
    assert get_pipeline("carrier_segmentation") is None
