"""v0.9.1: AI/face models default to <output>/_index/models."""
import json
import sys

import pytest

from photosorter import config, onboarding


@pytest.fixture(autouse=True)
def no_models_env(monkeypatch):
    monkeypatch.delenv("PHOTOSORTER_MODELS", raising=False)
    config.set_active_output(None)
    yield
    config.set_active_output(None)


def put_model(folder):
    f = folder / "siglip2" / "vision_model.onnx"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"onnx-bytes")
    return f


def save_output(out):
    (config.app_data_dir() / "gui.json").write_text(json.dumps({"output": str(out)}))


def app_json():
    p = config.app_data_dir() / "app.json"
    return json.loads(p.read_text()) if p.exists() else {}


def test_default_is_index_models_when_output_saved(tmp_path):
    out = tmp_path / "PhotoSorter"
    save_output(out)
    assert config.default_models_dir() == out / "_index" / "models"
    assert config.models_dir() == out / "_index" / "models"


def test_default_follows_active_output_from_cli_or_gui(tmp_path):
    save_output(tmp_path / "old")
    new = tmp_path / "new-library"
    config.set_active_output(new)
    assert config.models_dir() == new / "_index" / "models"


def test_no_output_keeps_app_data_default():
    assert config.models_dir() == config.app_data_dir() / "models"


def test_env_override_wins(tmp_path, monkeypatch):
    out = tmp_path / "lib"
    save_output(out)
    custom = tmp_path / "env-models"
    monkeypatch.setenv("PHOTOSORTER_MODELS", str(custom))
    assert config.models_dir() == custom
    assert onboarding.models_override_active()


def test_explicit_app_json_models_dir_wins(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    custom = tmp_path / "chosen"
    onboarding.set_models_dir(custom)
    assert app_json()["models_dir"] == str(custom)
    assert config.models_dir() == custom


def test_choosing_index_models_is_stored_as_default(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    onboarding.set_models_dir(out / "_index" / "models")
    assert app_json().get("models_dir", "") == ""
    other = tmp_path / "other"
    config.set_active_output(other)
    assert config.models_dir() == other / "_index" / "models", "default keeps following the output folder"


@pytest.mark.parametrize("legacy", ["output_models", "app_data"])
def test_existing_models_are_copied_into_index(tmp_path, legacy):
    out = tmp_path / "lib"
    save_output(out)
    src = out / "models" if legacy == "output_models" else config.app_data_dir() / "models"
    put_model(src)
    (src / "siglip2" / "half.onnx.part").write_bytes(b"partial")
    assert config.models_dir() == out / "_index" / "models"
    assert (out / "_index" / "models" / "siglip2" / "vision_model.onnx").read_bytes() == b"onnx-bytes"
    assert not (out / "_index" / "models" / "siglip2" / "half.onnx.part").exists()
    assert (src / "siglip2" / "vision_model.onnx").exists(), "originals are kept"
    assert not (out / "_index" / "models.copying").exists()


def test_index_models_already_present_are_not_replaced(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    put_model(config.app_data_dir() / "models").write_bytes(b"old")
    put_model(out / "_index" / "models").write_bytes(b"new")
    assert config.models_dir() == out / "_index" / "models"
    assert (out / "_index" / "models" / "siglip2" / "vision_model.onnx").read_bytes() == b"new"


def test_failed_copy_falls_back_to_existing_models(tmp_path, monkeypatch):
    out = tmp_path / "lib"
    save_output(out)
    old = config.app_data_dir() / "models"
    put_model(old)
    monkeypatch.setattr(config, "adopt_models", lambda src, dst: False)
    assert config.models_dir() == old


def test_override_does_not_trigger_copy(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    put_model(config.app_data_dir() / "models")
    custom = tmp_path / "chosen"
    onboarding.set_models_dir(custom)
    assert config.models_dir() == custom
    assert not (out / "_index" / "models" / "siglip2").exists()


def test_setup_suggests_index_models(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    put_model(config.app_data_dir() / "models")
    d = onboarding.first_run_defaults()
    assert d["models_dir"] == str(out / "_index" / "models")
    found = onboarding.find_existing_model_folders()
    assert config.app_data_dir() / "models" in found, "older models are offered for copying, no re-download"


def test_setup_shows_custom_override(tmp_path):
    out = tmp_path / "lib"
    save_output(out)
    custom = tmp_path / "chosen"
    onboarding.set_models_dir(custom)
    assert onboarding.first_run_defaults()["models_dir"] == str(custom)


def test_source_models_next_to_app_still_used_without_output(tmp_path, monkeypatch):
    inst = tmp_path / "src-install"
    (inst / "models").mkdir(parents=True)
    monkeypatch.setattr(config, "install_dir", lambda: inst)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert config.models_dir() == inst / "models"
