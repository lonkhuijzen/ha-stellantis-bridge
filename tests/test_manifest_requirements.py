"""Verify HA will request the same dependencies as the tested environment."""
import json
from importlib.metadata import version
from pathlib import Path

from packaging.requirements import Requirement


def test_manifest_matches_tested_dependencies():
    path = Path(__file__).parents[1] / "custom_components/stellantis_bridge/manifest.json"
    manifest = json.loads(path.read_text())
    for item in manifest["requirements"]:
        requirement = Requirement(item)
        assert version(requirement.name) in requirement.specifier, item
