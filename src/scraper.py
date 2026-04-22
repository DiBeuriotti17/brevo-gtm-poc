"""Signal ingestion. Loads pre-scraped LinkedIn posts.

In production: Apify LinkedIn Company Posts Scraper via their API.
For POC: pre-scraped JSON dataset eliminates network risk during live demo.
"""
import json
import logging
from pathlib import Path
from src.models import LinkedInPost

logger = logging.getLogger(__name__)


def load_scraped_posts(path: str = "data/raw/linkedin_posts.json") -> list[LinkedInPost]:
    """Loads scraped LinkedIn company posts from JSON.

    Args:
        path: Path to the scraped posts JSON file.

    Returns:
        List of validated LinkedInPost objects.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(
            f"Scraped posts not found at {path}. "
            f"Run scraper or verify data/raw/linkedin_posts.json exists."
        )

    with open(file_path, "r") as f:
        raw = json.load(f)

    posts = [LinkedInPost(**item) for item in raw]
    logger.info(f"Loaded {len(posts)} posts from {path}")
    return posts
