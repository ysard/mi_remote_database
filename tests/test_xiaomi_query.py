"""Test xiaomi_query module: Kookong set-top boxes via the /app/public API"""
import json
from unittest.mock import patch

from src.crypt_utils import build_public_url
from src.xiaomi_query import (
    public_result,
    kk_stb_brands_to_json,
    kk_stb_brand_to_json,
    kk_stb_model_to_json,
    crawl_models,
    crawl_brands,
)
from src.xiaomi_parser import (
    load_brand_list,
    load_brand_codes,
    get_vendors_model_ids,
)

# Responses of the API (app version 6383), IR codes truncated
BRANDS_RESPONSE = json.dumps({
    "code": 0, "message": "OK", "result": {"data": [
        {"brandid": 3650, "name": "DVB-T", "providers": [{"id": 3650, "type": "kk"}],
         "info": [{"name": "DVB-T", "country": "EN"}], "category": "other",
         "logo": "", "priority": 3, "deviceid": 2},
        {"brandid": 3505, "name": "D-Smart", "providers": [{"id": 3505, "type": "kk"}],
         "info": [{"name": "D-Smart", "country": "EN"}], "category": "other",
         "logo": "", "priority": 3, "deviceid": 2},
    ]}
})

MATCH_RESPONSE = json.dumps({
    "code": 0, "message": "OK", "result": {"matchs": [
        {"_id": "kk_2_3650_119", "brand": "3650", "frequency": 38000,
         "locales": {"MY": 1, "IN": 1, "ID": 1},
         "key": {"power": "fMhAi/M5Zdqn"}, "source": "kk", "device": 2},
        {"_id": "kk_2_3650_510", "brand": "3650", "frequency": 36000,
         "locales": {"MY": 4, "IN": 4, "ID": 4},
         "key": {"power": "kryF1r3w", "vol+": "kryF1r3x", "power_r": "kryF1r3y"},
         "source": "kk", "device": 2},
    ]}
})

KEYSET_RESPONSE = json.dumps({
    "code": 0, "message": "OK", "result": {"data": {
        "_id": "kk_2_3650_124", "frequency": 38000, "version": 1,
        "key": {"0": "AUqKko9/", "power": "AUqKko9a", "vol+": "AUqKko9b"},
    }}
})


def test_build_public_url():
    """Url of the unsigned API: JSON in a single data parameter, no opaque"""
    url = build_public_url(
        "/app/public/get_stb_match", {"country": "IT", "brandid": 3650}, no_execute=True
    )
    # Same encoding as the app
    expected = (
        "https://sg-urc.io.mi.com/app/public/get_stb_match"
        "?data=%7B%22country%22%3A%22IT%22%2C%22brandid%22%3A3650%7D"
    )
    assert url == expected


def test_public_result_error():
    """Failed queries give None; a successful query without result gives {}"""
    assert public_result('{"code": 500, "message": "error"}') is None
    assert public_result("<html>502 Bad Gateway</html>") is None
    assert public_result("[]") is None
    assert public_result('{"code": 0, "message": "OK", "result": null}') == {}

    # Nothing to write for failed queries
    for func in (kk_stb_brands_to_json, kk_stb_brand_to_json, kk_stb_model_to_json):
        assert func('{"code": 500, "message": "error"}') is None


def test_kk_stb_brands(tmp_path):
    """Brand list is loadable like a /controller/brand/list/1 dump"""
    filepath = tmp_path / "2_Set-top box_kk.json"
    filepath.write_text(kk_stb_brands_to_json(BRANDS_RESPONSE), encoding="utf-8")

    expected = {
        3650: {"name": "DVB-T", "deviceid": 2},
        3505: {"name": "D-Smart", "deviceid": 2},
    }
    assert load_brand_list(filepath) == expected


def test_kk_stb_brand(tmp_path):
    """Brand file is loadable like a /controller/match/tree/1 dump"""
    filepath = tmp_path / "DVB-T_3650.json"
    filepath.write_text(kk_stb_brand_to_json(MATCH_RESPONSE), encoding="utf-8")

    assert get_vendors_model_ids(filepath) == {"kk": {"kk_2_3650_119", "kk_2_3650_510"}}

    models = load_brand_codes(filepath)
    assert [model["_id"] for model in models] == ["kk_2_3650_119", "kk_2_3650_510"]
    assert models[1]["ir_zip_key_r"] == "kryF1r3y"


def test_kk_stb_brand_missing_source(tmp_path):
    """Models without source are assigned to the kk vendor"""
    response = json.dumps({"code": 0, "message": "OK", "result": {"matchs": [
        {"_id": "kk_2_1_1", "frequency": 38000, "key": {"power": "xxx"}},
    ]}})
    filepath = tmp_path / "Brand_1.json"
    filepath.write_text(kk_stb_brand_to_json(response), encoding="utf-8")
    assert get_vendors_model_ids(filepath) == {"kk": {"kk_2_1_1"}}


def test_kk_stb_model():
    """Model file has the format of a /controller/code/1 dump"""
    data = json.loads(kk_stb_model_to_json(KEYSET_RESPONSE))
    assert data["status"] == 0
    assert data["data"]["frequency"] == 38000
    assert set(data["data"]["key"]) == {"0", "power", "vol+"}

    # Unknown model
    empty = '{"code": 0, "message": "OK", "result": {"data": null}}'
    assert json.loads(kk_stb_model_to_json(empty)) == {"status": 0, "data": []}


@patch("src.xiaomi_query.time.sleep")
@patch("src.xiaomi_query.get_json_model", return_value='{"status":0,"data":[]}')
@patch("src.xiaomi_query.get_json_kk_stb_model", return_value='{"status":0,"data":[]}')
def test_crawl_models_routing(mock_kk_stb, mock_model, _mock_sleep, tmp_path, monkeypatch):
    """Kookong set-top box models are queried via the /app/public API"""
    # crawl_models expects a path relative to the current directory
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    crawl_models("models", {"kk_2_3650_124", "kk_s_in100_20"}, vendorid="kk")

    mock_kk_stb.assert_called_once_with("kk_2_3650_124")
    mock_model.assert_called_once_with("kk_s_in100_20", vendorid="kk")
    assert (tmp_path / "models" / "kk_2_3650_124.json").exists()


@patch("src.xiaomi_query.time.sleep")
@patch("src.xiaomi_query.get_json_kk_stb_model", return_value=None)
def test_crawl_models_failed_query(_mock_kk_stb, _mock_sleep, tmp_path, monkeypatch):
    """Nothing is written for a failed query, so it is retried on the next dump"""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    crawl_models("models", {"kk_2_3650_124"}, vendorid="kk")
    assert not list((tmp_path / "models").iterdir())


@patch("src.xiaomi_query.time.sleep")
def test_crawl_brands_query(_mock_sleep, tmp_path, monkeypatch):
    """Brands are queried with the given function; names are usable as filenames"""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "stb").mkdir()
    responses = {3650: '{"status":0,"data":{"tree":{},"others":[]}}', 42: None}
    brands = {
        3650: {"name": "DVB-T", "deviceid": 2},
        4000: {"name": "Foo/Bar", "deviceid": 2},
        42: {"name": "Failed", "deviceid": 2},
    }
    crawl_brands("stb", brands, query=lambda brand_id: responses.get(brand_id, "{}"))

    assert sorted(p.name for p in (tmp_path / "stb").iterdir()) == [
        "DVB-T_3650.json", "Foo_Bar_4000.json",
    ]
