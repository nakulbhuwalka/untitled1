#!/usr/bin/env python3
"""
Karpathy LLM Wiki Builder
Pulls LLM-related pages from enterprise Confluence and generates a structured wiki.

Usage:
    python main.py [--config config.yaml] [--dry-run] [--spaces ENG ML] [--cql "..."]

Environment variables (override config.yaml):
    CONFLUENCE_URL
    CONFLUENCE_USERNAME
    CONFLUENCE_API_TOKEN
    WIKI_OUTPUT_DIR
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from tqdm import tqdm

# Make sibling packages importable when running from this directory
sys.path.insert(0, str(Path(__file__).parent))

from confluence.client import ConfluenceClient
from processor.content_processor import ContentProcessor
from generator.wiki_generator import WikiGenerator

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("llm_wiki")


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def apply_env_overrides(cfg: dict) -> None:
    c = cfg.setdefault("confluence", {})
    if url := os.getenv("CONFLUENCE_URL"):
        c["url"] = url
    if user := os.getenv("CONFLUENCE_USERNAME"):
        c["username"] = user
    if token := os.getenv("CONFLUENCE_API_TOKEN"):
        c["api_token"] = token
    w = cfg.setdefault("wiki", {})
    if out := os.getenv("WIKI_OUTPUT_DIR"):
        w["output_dir"] = out


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def build_wiki(cfg: dict, dry_run: bool, space_filter: list[str], cql_override: str) -> None:
    cc = cfg["confluence"]
    wc = cfg["wiki"]
    pc = cfg.get("processing", {})

    client = ConfluenceClient(
        url=cc["url"],
        username=cc.get("username") or os.getenv("CONFLUENCE_USERNAME", ""),
        api_token=cc.get("api_token") or os.getenv("CONFLUENCE_API_TOKEN", ""),
    )

    processor = ContentProcessor(
        topics=wc.get("topics", []),
        strip_macros=pc.get("strip_macros", True),
        max_length=pc.get("max_content_length", 0),
    )

    generator = WikiGenerator(
        output_dir=wc.get("output_dir", "wiki_output"),
        title=wc.get("title", "LLM Wiki"),
        description=wc.get("description", ""),
    )

    # ---- Fetch pages -------------------------------------------------------
    all_pages = []

    if cql_override:
        logger.info("Fetching via CQL: %s", cql_override)
        raw_pages = client.search_pages(cql_override, max_results=2000)
        all_pages.extend(raw_pages)
    else:
        spaces = space_filter or cc.get("spaces") or []
        labels = cc.get("labels") or []
        title_kws = cc.get("title_keywords") or []
        max_per_space = cc.get("max_pages_per_space", 0)

        if spaces:
            space_list = client.get_spaces(spaces)
        else:
            logger.info("No spaces specified — fetching all accessible spaces")
            space_list = client.get_spaces()

        for space in space_list:
            logger.info("Fetching pages from space: %s (%s)", space.name, space.key)
            count = 0
            for page in client.get_pages_in_space(
                space.key,
                labels=labels if labels else None,
                title_keywords=title_kws if title_kws else None,
                max_pages=max_per_space,
            ):
                all_pages.append(page)
                count += 1
            logger.info("  → collected %d pages from %s", count, space.key)

    logger.info("Total pages fetched: %d", len(all_pages))

    if dry_run:
        logger.info("[dry-run] Would process %d pages. Exiting.", len(all_pages))
        for p in all_pages[:20]:
            print(f"  {p.space_key:10s}  {p.title}")
        if len(all_pages) > 20:
            print(f"  … and {len(all_pages) - 20} more")
        return

    # ---- Process -----------------------------------------------------------
    processed = []
    for page in tqdm(all_pages, desc="Processing pages", unit="page"):
        result = processor.process(page)
        if result and result.markdown.strip():
            processed.append(result)

    logger.info("Successfully processed %d / %d pages", len(processed), len(all_pages))

    # ---- Generate ----------------------------------------------------------
    generator.generate(processed)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build a Karpathy-style LLM wiki from Confluence")
    p.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    p.add_argument("--dry-run", action="store_true", help="Fetch pages but don't write output")
    p.add_argument("--spaces", nargs="+", metavar="KEY", help="Confluence space keys to scrape")
    p.add_argument("--cql", default="", help="CQL query to select pages (overrides space/label filters)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    cfg_path = Path(args.config)
    if not cfg_path.exists():
        logger.error("Config file not found: %s", cfg_path)
        sys.exit(1)

    cfg = load_config(str(cfg_path))
    apply_env_overrides(cfg)

    cc = cfg.get("confluence", {})
    if not cc.get("url") or not cc.get("username") or not cc.get("api_token"):
        logger.error(
            "Confluence credentials missing. Set CONFLUENCE_URL, CONFLUENCE_USERNAME, "
            "and CONFLUENCE_API_TOKEN environment variables (or update config.yaml)."
        )
        sys.exit(1)

    build_wiki(cfg, dry_run=args.dry_run, space_filter=args.spaces or [], cql_override=args.cql)


if __name__ == "__main__":
    main()
