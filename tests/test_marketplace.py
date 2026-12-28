"""Check the direct-from-repository layout using HA Core's Marketplace parser."""

import json
from pathlib import Path

from homeassistant.components.marketplace.repositories.base import RepositoryManifest
from homeassistant.components.marketplace.repositories.integration import (
    _check_loadable_manifest,
    _is_loadable_version,
    _validated_domain,
)


def test_marketplace_source_install():
    root = Path(__file__).resolve().parents[1]
    metadata = RepositoryManifest.from_dict(
        json.loads((root / "hacs.json").read_text())
    )
    assert not metadata.zip_release and not metadata.content_in_root
    assert metadata.homeassistant == "2026.12.3"
    manifests = list(root.glob("custom_components/*/manifest.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text())
    folder = manifests[0].parent
    assert _validated_domain(manifest["domain"]) == folder.name
    _check_loadable_manifest(folder, manifest["domain"])
    assert _is_loadable_version(manifest["version"])
    assert manifest["name"] == metadata.name == "Stellantis Bridge"
    assert manifest["requirements"] == ["py-stellantis-ssdp==0.3.5"]
    for path in [
        "__init__.py",
        "config_flow.py",
        "stellantis_psa/__init__.py",
        "stellantis_psa/client.py",
        "stellantis_psa/profiles.py",
        "translations/nl.json",
        "translations/en.json",
    ]:
        assert (folder / path).is_file()
