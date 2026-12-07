
"""
Generate one chess Short and publish it to YouTube.
"""

import os
import sys
import json
import asyncio
import logging
import argparse

from dotenv import load_dotenv

load_dotenv()

from pipeline.daily import publish_daily, FORMATS


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger("publish")


def write_summary(summary: dict):
    """Write run summary for GitHub Actions."""

    os.makedirs("outputs", exist_ok=True)

    with open(
        "outputs/last_run.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(summary, file, indent=2)

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")

    if not step_summary:
        return

    lines = ["## Daily Short", ""]

    for key in (
        "status",
        "count",
        "requested_count",
        "format",
        "formats",
        "title",
        "titles",
        "youtube_url",
        "youtube_urls",
        "privacy",
        "reason",
        "error",
        "errors",
    ):

        if summary.get(key):
            lines.append(
                f"- **{key}**: {summary[key]}"
            )

    with open(step_summary, "a", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        "--format",
        choices=FORMATS + ["auto"],
        default="auto"
    )

    parser.add_argument(
        "--privacy",
        choices=["public", "unlisted", "private"],
        default=os.environ.get("YOUTUBE_PRIVACY") or "public"
    )

    parser.add_argument(
        "--no-upload",
        action="store_true"
    )

    parser.add_argument(
        "--force",
        action="store_true"
    )

    parser.add_argument(
        "--count",
        type=int,
        default=int(os.environ.get("DAILY_SHORT_COUNT", "1"))
    )

    args = parser.parse_args()

    try:

        summary = asyncio.run(
            publish_daily(
                fmt=None if args.format == "auto" else args.format,
                upload=not args.no_upload,
                privacy=args.privacy,
                force=args.force,
                count=args.count,
            )
        )

    except Exception as error:

        logger.exception("Daily publish failed")

        write_summary({
            "status": "failed",
            "error": str(error)
        })

        sys.exit(1)

    write_summary(summary)

    logger.info(
        "Done: %s",
        json.dumps(summary)
    )


if __name__ == "__main__":
    main()
