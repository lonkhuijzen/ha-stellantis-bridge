"""Optional local archive of the same files the Marketplace installs."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
COMPONENT = Path("custom_components/stellantis_bridge")


def build(output):
    sources = ROOT / COMPONENT / "stellantis_psa"
    if not (sources / "client.py").is_file() or not (sources / "__init__.py").is_file():
        raise ValueError("Missing bundled PSA module")
    output.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as z:
        for pattern in ("*.py", "manifest.json", "strings.json", "translations/*.json"):
            for p in sorted((ROOT / COMPONENT).glob(pattern)):
                z.write(p, p.relative_to(ROOT))
        for filename in ("__init__.py", "client.py", "profiles.py"):
            z.write(sources / filename, COMPONENT / "stellantis_psa" / filename)
    with ZipFile(output) as z:
        if z.testzip() is not None:
            raise ValueError("Archive verification failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=ROOT / "dist" / "ha-stellantis-bridge-0.1.2.zip"
    )
    args = parser.parse_args()
    build(args.output)
