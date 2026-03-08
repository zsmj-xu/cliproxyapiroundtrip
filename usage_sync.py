#!/usr/bin/env python3

"""Router usage export/import helper CLI."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import requests
import yaml

CONFIG_DEFAULT_PATH = Path(__file__).with_name("config.yaml")
DEFAULT_EXPORT_FILENAME = "usage-export.json"
DEFAULT_ROUNDTRIP_FILENAME = "usage-roundtrip.json"
ENV_BASE_URL = "ROUTER_USAGE_BASE_URL"
ENV_TOKEN = "ROUTER_USAGE_TOKEN"
ENV_EXPORT_DIR = "ROUTER_USAGE_EXPORT_DIR"


class UsageSyncError(Exception):
    """Domain-specific error for CLI failures."""


def load_config(path: str | None) -> Dict[str, Any]:
    config_path = Path(path) if path else CONFIG_DEFAULT_PATH
    if not config_path.exists():
        return {}

    try:
        with config_path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except yaml.YAMLError as exc:  # pragma: no cover - YAML errors are rare
        raise UsageSyncError(f"Failed to parse config file {config_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise UsageSyncError(f"Config file {config_path} must contain a mapping")

    return data


def resolve_settings(args: argparse.Namespace, config: Dict[str, Any]) -> Tuple[str, str, str | None]:
    base_url = args.base_url or os.environ.get(ENV_BASE_URL) or config.get("base_url")
    token = args.token or os.environ.get(ENV_TOKEN) or config.get("token")
    export_dir = args.export_dir or os.environ.get(ENV_EXPORT_DIR) or config.get("export_dir")

    if not base_url:
        raise UsageSyncError("Base URL is required. Provide it via config, env, or --base-url.")

    if not token:
        raise UsageSyncError("Token is required. Provide it via config, env, or --token.")

    return base_url.rstrip("/"), token, export_dir


def determine_path(explicit_path: str | None, export_dir: str | None, default_name: str) -> Path:
    if explicit_path:
        return Path(explicit_path)

    base_dir = Path(export_dir) if export_dir else Path(".")
    return base_dir / default_name


def export_usage(base_url: str, token: str, output_path: Path) -> Path:
    url = f"{base_url}/usage/export"
    try:
        response = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise UsageSyncError(f"Export request failed: {exc}") from exc

    try:
        data = response.json()
    except ValueError as exc:  # pragma: no cover - API should always send JSON
        raise UsageSyncError("Export response was not valid JSON") from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")

    return output_path


def import_usage(base_url: str, token: str, input_path: Path) -> None:
    if not input_path.exists():
        raise UsageSyncError(f"Input file {input_path} not found")

    try:
        with input_path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except json.JSONDecodeError as exc:
        raise UsageSyncError(f"Failed to parse JSON from {input_path}: {exc}") from exc

    url = f"{base_url}/usage/import"
    try:
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise UsageSyncError(f"Import request failed: {exc}") from exc


def handle_roundtrip(base_url: str, token: str, file_path: Path, prompt: bool) -> None:
    export_usage(base_url, token, file_path)
    print(f"Exported usage stats to {file_path}.")

    if prompt:
        input("Restart the router service now, then press Enter to import the saved stats...")

    import_usage(base_url, token, file_path)
    print(f"Imported usage stats from {file_path}.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Router usage export/import helper")
    parser.add_argument("--config", help="Path to configuration file (default: config.yaml)")
    parser.add_argument("--base-url", help="Override the router API base URL")
    parser.add_argument("--token", help="Override the router API token")
    parser.add_argument("--export-dir", help="Default directory for export files")

    subparsers = parser.add_subparsers(dest="command", required=True)

    export_parser = subparsers.add_parser("export", help="Export router usage data to JSON")
    export_parser.add_argument("--output", "-o", help="Path to write export JSON (defaults to export dir)")

    import_parser = subparsers.add_parser("import", help="Import router usage data from JSON")
    import_parser.add_argument("--input", "-i", help="Path to JSON file to import")

    roundtrip_parser = subparsers.add_parser(
        "roundtrip",
        help="Export, wait for restart, then import using a single file",
    )
    roundtrip_parser.add_argument(
        "--file",
        "-f",
        help="Temporary file path to use for the roundtrip workflow",
    )
    roundtrip_parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Do not pause for manual confirmation between export and import",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        base_url, token, export_dir = resolve_settings(args, config)

        if args.command == "export":
            output_path = determine_path(args.output, export_dir, DEFAULT_EXPORT_FILENAME)
            export_usage(base_url, token, output_path)
            print(f"Usage counters exported to {output_path}")
        elif args.command == "import":
            input_path = (
                Path(args.input)
                if args.input
                else determine_path(None, export_dir, DEFAULT_EXPORT_FILENAME)
            )
            import_usage(base_url, token, input_path)
            print(f"Usage counters imported from {input_path}")
        elif args.command == "roundtrip":
            file_path = determine_path(args.file, export_dir, DEFAULT_ROUNDTRIP_FILENAME)
            handle_roundtrip(base_url, token, file_path, prompt=not args.no_prompt)
    except UsageSyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
