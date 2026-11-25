import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from src.data_import.limbusdeck_parser import parse_identity_html


BASE = "https://limbusdeck.com"
AGENT = "LimbusDiploma-Research/1.0"

HTML_DIR = Path("data/external/limbusdeck/html")
JSON_DIR = Path("data/interim/limbusdeck_batch")


def fetch(url):
    parsed = urlparse(url)

    if (
        parsed.scheme != "https"
        or parsed.hostname != "limbusdeck.com"
    ):
        raise ValueError(f"Unexpected URL: {url}")

    request = Request(
        url,
        headers={
            "User-Agent": AGENT,
            "Accept": "text/html, application/xml",
        },
    )

    with urlopen(request, timeout=30) as response:
        final = urlparse(response.url)

        if final.hostname != "limbusdeck.com":
            raise ValueError("Unexpected redirect")

        return response.read()


def get_robots():
    text = fetch(BASE + "/robots.txt").decode(
        "utf-8-sig", errors="replace"
    )

    parser = RobotFileParser()
    parser.parse(text.splitlines())

    return parser


def discover_identity_urls(robots):
    queue = [BASE + "/sitemap.xml"]
    seen = set()
    identities = set()

    while queue:
        url = queue.pop(0)

        if url in seen:
            continue

        if len(seen) >= 30:
            raise RuntimeError("Sitemap traversal limit reached")

        if not robots.can_fetch(AGENT, url):
            raise RuntimeError(f"Sitemap disallowed: {url}")

        seen.add(url)

        root = ElementTree.fromstring(fetch(url))

        namespace = {
            "s": "http://www.sitemaps.org/schemas/sitemap/0.9"
        }

        if root.tag.endswith("sitemapindex"):
            children = [
                element.text.strip()
                for element in root.findall(
                    ".//s:sitemap/s:loc", namespace
                )
                if element.text
            ]

            queue.extend(children)

        elif root.tag.endswith("urlset"):
            for element in root.findall(
                ".//s:url/s:loc", namespace
            ):
                if not element.text:
                    continue

                address = element.text.strip()
                parsed = urlparse(address)

                if (
                    parsed.hostname == "limbusdeck.com"
                    and parsed.path.startswith(
                        "/en/database/identities/"
                    )
                    and parsed.path.rstrip("/")
                    != "/en/database/identities"
                ):
                    identities.add(address)

    return sorted(identities)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--limit", type=int, default=5)
    cli.add_argument("--slug", action="append", help="Collect only these observed Identity slugs")
    args = cli.parse_args()

    if not 1 <= args.limit <= 50:
        raise ValueError("Limit must be between 1 and 50")

    print("=== STEP 486: LIMBUSDECK BATCH IMPORT ===")

    robots = get_robots()
    if args.slug:
        if any(not re.fullmatch(r"[a-z0-9-]+", slug) for slug in args.slug):
            raise ValueError("Invalid Identity slug")
        urls = [f"{BASE}/en/database/identities/{slug}" for slug in dict.fromkeys(args.slug)]
    else:
        urls = discover_identity_urls(robots)

    print("Identity URLs discovered:", len(urls))

    existing = 0
    candidates = []

    for url in urls:
        slug = urlparse(url).path.rstrip("/").split("/")[-1]

        html_path = HTML_DIR / f"{slug}.html"
        json_path = JSON_DIR / f"{slug}.json"

        if html_path.exists() or json_path.exists():
            existing += 1
            continue

        if not robots.can_fetch(AGENT, url):
            continue

        candidates.append((url, slug, html_path, json_path))

    selected = candidates[:args.limit]

    print("Already saved under batch filenames:", existing)
    print("Selected for collection:", len(selected))

    if not selected:
        print("No new pages selected")
        return

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    JSON_DIR.mkdir(parents=True, exist_ok=True)

    for index, (url, slug, html_path, json_path) in enumerate(
        selected, start=1
    ):
        print(f"\n[{index}/{len(selected)}] {slug}")

        try:
            if index > 1:
                time.sleep(3)

            raw = fetch(url)

            issues = []

            try:
                result = parse_identity_html(
                    raw.decode("utf-8-sig", errors="replace"),
                    source_url=url,
                )
            except Exception as parse_error:
                result = {
                    "source": "LimbusDeck",
                    "source_url": url,
                    "identity_name": slug,
                    "skills": [],
                    "defense_skills": [],
                    "passives": [],
                }
                issues.append(
                    "parser_error: "
                    + type(parse_error).__name__
                    + ": "
                    + str(parse_error)[:500]
                )

            skills = result.get("skills", [])
            slots = {skill.get("slot") for skill in skills}

            if len(skills) != 3 or slots != {1, 2, 3}:
                issues.append(
                    "incomplete_attack_skills"
                )

            for skill in skills:
                if skill.get("nominal_max_check") is not True:
                    issues.append(
                        "nominal_check_failed_s"
                        + str(skill.get("slot", "unknown"))
                    )

            digest = hashlib.sha256(raw).hexdigest()

            result["source_snapshot"] = {
                "url": url,
                "retrieved_at_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "sha256": digest,
                "html_file": html_path.as_posix(),
            }

            result["target_standard_verified_by_page"] = False
            result["collection_issues"] = issues
            result["status"] = (
                "needs_review"
                if issues
                else "candidate_requires_level_and_uptie_verification"
            )

            # Refuse overwrites, including files created
            # by another process since discovery.
            with html_path.open("xb") as file:
                file.write(raw)

            with json_path.open(
                "x", encoding="utf-8"
            ) as file:
                json.dump(
                    result,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )

            print(
                "REVIEW:" if issues else "PASS:",
                result["identity_name"]
            )
            print("Skills:", len(skills))
            print("Passives:", len(result.get("passives", [])))
            print("SHA-256:", digest)
            print("Issues:", issues)
            print("Standard verified: NO")

        except Exception as error:
            print(
                "ERROR:",
                type(error).__name__,
                str(error)[:300],
            )

    print("\n=== FINAL STATUS ===")
    print("Batch collection completed")
    print("Main catalog unchanged")
    print("Optimizer unchanged")
    print("Support Passive holdout not accessed")


if __name__ == "__main__":
    main()
