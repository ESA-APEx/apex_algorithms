import json
import os
import re
import subprocess
from copy import deepcopy
from pathlib import Path

import jsonschema
import pytest
import requests
from apex_algorithm_qa_tools.common import get_project_root
from apex_algorithm_qa_tools.records import (
    get_platform_ogc_record_schema,
    get_platform_ogc_records,
    get_provider_ogc_record_schema,
    get_provider_ogc_records,
    get_service_ogc_records,
    validate_service_ogc_record,
)


def test_get_service_ogc_records():
    records = get_service_ogc_records()
    assert len(records) > 0


def test_get_platform_ogc_records():
    records = get_platform_ogc_records()
    assert len(records) > 0


# TODO: tests to check uniqueness of records ids?


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=get_project_root(), capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _get_current_branch_and_repo() -> tuple[str | None, str]:
    """Branch and `owner/repo` that the current checkout lives on (PR head in CI, else local git)."""
    default_repo = "ESA-APEx/apex_algorithms"
    branch = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME")
    repo = None
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and Path(event_path).exists():
        event = json.loads(Path(event_path).read_text())
        repo = (event.get("pull_request", {}).get("head", {}).get("repo") or {}).get("full_name")
    if not branch:
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        if branch == "HEAD":
            branch = None
        if branch and not repo:
            remote = _git("config", f"branch.{branch}.remote")
            url = _git("remote", "get-url", remote) if remote else None
            if url and (m := re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)):
                repo = m.group(1)
    return branch or None, repo or default_repo


def _rewrite_main_link_to_current_branch(href: str) -> str:
    """Point raw GitHub links of this repo at the current branch (and fork) instead of `main`."""
    prefix = "https://raw.githubusercontent.com/ESA-APEx/apex_algorithms/refs/heads/main/"
    branch, repo = _get_current_branch_and_repo()
    if branch and href.startswith(prefix):
        return f"https://raw.githubusercontent.com/{repo}/refs/heads/{branch}/" + href[len(prefix) :]
    return href


@pytest.mark.parametrize(
    "record",
    [
        # Use scenario id as parameterization id to give nicer test names.
        pytest.param(record, id=record["data"]["id"])
        for record in get_service_ogc_records()
    ],
)
def test_service_record_validation(record):
    ## Validate if record file is located at the expected path '*/{record['data']['id']}/records/{record['data']['id']}.json'
    assert record["path"].endswith(f"{record['data']['id']}/records/{record['data']['id']}.json"), (
        f"Record file is not located at the expected path '*/{record['data']['id']}/records/{record['data']['id']}.json'"
    )

    ## Validate record against the service OGC record schema.
    validate_service_ogc_record(record["data"])

    ## Validate if the links in the record is returning a 200 OK response.
    for link in record["data"].get("links", []):
        assert "href" in link, f"Link in record '{record['data']['id']}' is missing 'href' field"
        href = _rewrite_main_link_to_current_branch(link["href"])
        if href.startswith("http"):
            try:
                response = requests.head(href, timeout=10)
            except requests.RequestException as e:
                raise Exception(f"Failed to request {href=}: {e}") from e
            assert response.status_code in [200, 301, 302, 308, 401, 403], (
                f"Link '{href}' in record '{record['data']['id']}' is not returning a valid response (200, 301, 302, 308, 401, 403), got {response.status_code}"
            )


@pytest.mark.parametrize(
    "record",
    [
        # Use scenario id as parameterization id to give nicer test names.
        pytest.param(record, id=record["data"]["id"])
        for record in get_platform_ogc_records()
    ],
)
def test_platform_record_validation(record):
    record_name = Path(record["path"]).name
    assert record_name == f"{record['data']['id']}.json", (
        f"Record file name '{record_name}' does not match record id '{record['data']['id']}'"
    )
    jsonschema.validate(instance=record["data"], schema=get_platform_ogc_record_schema())


@pytest.mark.parametrize(
    "record",
    [pytest.param(record, id=record["data"]["id"]) for record in get_service_ogc_records()],
)
def test_service_record_platform_link_titles(record):
    platforms = {Path(platform["path"]).resolve(): platform["data"] for platform in get_platform_ogc_records()}
    for link in record["data"].get("links", []):
        if link["rel"] == "platform":
            platform_path = (Path(record["path"]).parent / link["href"]).resolve()
            platform = platforms[platform_path]
            assert link.get("title") == platform["properties"]["short_title"], (
                f"Platform link '{link['href']}' in record '{record['data']['id']}' "
                f"must have title {platform['properties']['short_title']!r}"
            )


def test_algorithm_provider_records_():
    # Test that there is at least one provider record based on the folder structure in the algorithm_repo directory.
    # For each subfolder in the `algorithm_catalog` folder, there should be exactly one provider record with a matching `record.json`.
    algorithm_catalog_dir: Path = get_project_root() / "algorithm_catalog"
    subdirs = [p.name for p in algorithm_catalog_dir.iterdir() if p.is_dir()]
    assert len(subdirs) > 0, "No subfolders found under algorithm_catalog"

    for subdir in subdirs:
        assert (algorithm_catalog_dir / subdir / "record.json").exists(), f"Missing record.json for provider '{subdir}'"


@pytest.mark.parametrize(
    "record",
    [
        # Use scenario id as parameterization id to give nicer test names.
        pytest.param(record, id=record["data"]["id"])
        for record in get_provider_ogc_records()
    ],
)
def test_provider_record_validation(record):
    jsonschema.validate(instance=record["data"], schema=get_provider_ogc_record_schema())


@pytest.mark.parametrize(
    "invalid_certification",
    [
        {"category": "validated"},
        {"funding": "esa"},
        {"category": "community_contributed", "funding": "esa"},
        {"category": "r_and_d", "funding": "third_party"},
        {"category": "validated", "funding": "esa", "extra": "not-allowed"},
    ],
)
def test_service_record_validation_rejects_malformed_certification_metadata(
    invalid_certification,
):
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["certification"] = invalid_certification

    with pytest.raises(jsonschema.ValidationError):
        validate_service_ogc_record(record)


def test_service_record_validation_accepts_valid_certification_metadata():
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["certification"] = {
        "category": "validated",
        "funding": "esa",
    }

    validate_service_ogc_record(record)


def test_service_record_validation_accepts_optional_degressive_license_price():
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"].pop("degressive_license_price", None)
    validate_service_ogc_record(record)

    record["properties"]["degressive_license_price"] = {
        "tiers": [
            {"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350},
            {"min_area_km2": 10, "max_area_km2": 100, "credits_per_ha": 100},
            {"min_area_km2": 100, "max_area_km2": 1000, "credits_per_ha": 10},
        ]
    }
    validate_service_ogc_record(record)


def test_service_record_validation_accepts_degressive_license_price_description():
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["degressive_license_price"] = {
        "tiers": [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350}],
        "description": "## Terms\n\n- Example license term",
    }
    validate_service_ogc_record(record)


def test_service_record_validation_rejects_non_string_degressive_license_price_description():
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["degressive_license_price"] = {
        "tiers": [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350}],
        "description": 1,
    }
    with pytest.raises(jsonschema.ValidationError):
        validate_service_ogc_record(record)


@pytest.mark.parametrize(
    "tiers",
    [
        [],
        [{"min_area_km2": 0, "max_area_km2": 10}],
        [{"min_area_km2": -1, "max_area_km2": 10, "credits_per_ha": 350}],
        [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": -1}],
        [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350, "currency": "credits"}],
    ],
)
def test_service_record_validation_rejects_malformed_degressive_license_price(tiers):
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["degressive_license_price"] = {"tiers": tiers}

    with pytest.raises(jsonschema.ValidationError):
        validate_service_ogc_record(record)


@pytest.mark.parametrize("minimum,maximum", [(100, 10), (10, 10)])
def test_service_record_validation_rejects_invalid_degressive_license_price_bounds(minimum, maximum):
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["degressive_license_price"] = {
        "tiers": [
            {"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350},
            {"min_area_km2": minimum, "max_area_km2": maximum, "credits_per_ha": 100},
        ]
    }

    with pytest.raises(jsonschema.ValidationError, match="min_area_km2 must be less than max_area_km2") as exc:
        validate_service_ogc_record(record)
    assert list(exc.value.path) == ["properties", "degressive_license_price", "tiers", 1]


@pytest.mark.parametrize(
    "pricing",
    [
        [],
        [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350}],
        {},
        {"tiers": [{"min_area_km2": 0, "max_area_km2": 10, "credits_per_ha": 350}], "extra": True},
    ],
)
def test_service_record_validation_rejects_malformed_degressive_license_price_object(pricing):
    record = deepcopy(get_service_ogc_records()[0]["data"])
    record["properties"]["degressive_license_price"] = pricing
    with pytest.raises(jsonschema.ValidationError):
        validate_service_ogc_record(record)
