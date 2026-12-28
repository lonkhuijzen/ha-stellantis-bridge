"""Build from an adjacent PSA source checkout without embedding git credentials."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
COMPONENT = Path("custom_components/stellantis_bridge")


def build(psa, output):
    sources = psa / "src" / "stellantis_psa"
    if not (sources / "client.py").is_file() or not (sources / "__init__.py").is_file():
        raise ValueError("Expected a py-stellantis-psa source checkout")
    output.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as z:
        for pattern in ("*.py", "manifest.json", "strings.json", "translations/*.json"):
            for p in sorted((ROOT / COMPONENT).glob(pattern)):
                z.write(p, p.relative_to(ROOT))
        for filename in ("__init__.py", "client.py"):
            z.write(sources / filename, COMPONENT / "stellantis_psa" / filename)
    with ZipFile(output) as z:
        if z.testzip() is not None:
            raise ValueError("Archive verification failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("psa", type=Path)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "dist" / "ha-stellantis-bridge-0.1.0.zip"
    )
    args = parser.parse_args()
    build(args.psa, args.output)
