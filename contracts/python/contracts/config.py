"""Shared, immutable-at-launch configuration and CLI arguments."""

import json
import re
from functools import lru_cache
from pathlib import Path

import yaml
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parents[3]
STAGES = (
    "variant_fetcher",
    "structure_modeling",
    "target_validation",
    "target_assessment",
)
GENE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
DATA = (
    "variant_input.json",
    "scores.json",
    "prioritized_variants.json",
    "assessment_scores.json",
)
SOURCES = ROOT / "data/sources"


@lru_cache
def validator(name):
    schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())
    if (
        "allOf" in schema
        and schema["allOf"][0].get("$ref") == "base_manifest.schema.json"
    ):
        schema["allOf"][0] = json.loads(
            (ROOT / "schemas/base_manifest.schema.json").read_text()
        )
    return Draft7Validator(schema)


def validate(name, data):
    error = next(validator(name).iter_errors(data), None)
    if error:
        raise ValueError(f"{name} {error.json_path}: {error.message}")


def load_config(gene=None, directory=None):
    directory = directory or ROOT / "configs"
    cfg = yaml.safe_load((directory / "default.yaml").read_text())
    if not isinstance(cfg, dict) or not isinstance(cfg.get("variant_fetcher"), dict):
        raise ValueError("default.yaml: 缺少 variant_fetcher")
    if gene is not None:
        cfg["variant_fetcher"]["gene"] = gene
    validate("pipeline_config", cfg)
    plan = yaml.safe_load((directory / "target_assessment.yaml").read_text())
    validate("target_assessment_config", plan)
    plan.setdefault("score_threshold", 0.5)
    cfg["assessment"] = plan
    json.dumps(cfg, allow_nan=False)
    return cfg


def command(stage, base, cfg):
    vf, sm, tv, ta = STAGES
    seed = base / vf / DATA[0]
    args = ["run-" + stage.replace("_", "-"), "--output-dir", str(base / stage)]
    if stage == vf:
        opts = cfg[vf]
    elif stage == sm:
        opts = {"input": seed, **cfg["structure"]}
    elif stage == tv:
        opts = {"input": seed, "scores": base / sm / DATA[1], **cfg["target"]}
    elif stage == ta:
        opts = {
            "input": base / tv / DATA[2],
            "structure_manifest": base / sm / "manifest.json",
            "plan": base / "plan.json",
            "sources_dir": SOURCES,
        }
    else:
        raise ValueError(stage)
    for key, value in opts.items():
        flag = "--" + key.replace("_", "-")
        if isinstance(value, bool):
            if value:
                args.append(flag)
        else:
            for item in value if isinstance(value, list) else [value]:
                args.extend([flag, str(item)])
    return args
