"""Output module. Exports to CSV and Google Sheets.

Google Sheets is the canonical demo output. CSV is backup.
"""
import csv
import logging
from pathlib import Path
from src.models import Lead

logger = logging.getLogger(__name__)


CSV_HEADERS = [
    "Priority",
    "Company",
    "Industry",
    "Size",
    "Buyer Name",
    "Buyer Title",
    "Buyer Email",
    "Champion Name",
    "Champion Title",
    "Champion Email",
    "Tech Stack",
    "Recent Funding",
    "Assigned Wedge",
    "Wedge Angle",
    "Message Preview",
    "Signal Source",
    "Post URL",
]


def lead_to_row(lead: Lead) -> list[str]:
    """Converts a Lead to a CSV row."""
    buyer = next((c for c in lead.contacts if c.role == "primary_buyer"), None)
    champion = next((c for c in lead.contacts if c.role == "champion"), None)

    return [
        lead.priority or "",
        lead.company_name,
        lead.industry,
        lead.company_size,
        buyer.name if buyer else "",
        buyer.title if buyer else "",
        buyer.email if buyer else "",
        champion.name if champion else "",
        champion.title if champion else "",
        champion.email if champion else "",
        ", ".join(lead.tech_stack),
        "Yes" if lead.recent_funding else "No",
        lead.wedge or "",
        lead.wedge_angle or "",
        (lead.message_draft or "")[:100] + "..." if lead.message_draft else "",
        "newsletter_intent",
        lead.post_url,
    ]


def export_csv(leads: list[Lead], path: str = "data/output/prospects.csv") -> None:
    """Exports leads to CSV."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)

    # Sort by priority HIGH > MEDIUM > LOW
    priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    sorted_leads = sorted(leads, key=lambda l: priority_order.get(l.priority or "LOW", 3))

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADERS)
        for lead in sorted_leads:
            writer.writerow(lead_to_row(lead))

    logger.info(f"Exported {len(sorted_leads)} leads to {path}")


def export_google_sheet(leads: list[Lead], sheet_name: str = None, credentials_path: str = None) -> str | None:
    """Exports leads to Google Sheets.

    Requires Google Sheets API credentials. If credentials missing,
    returns None and skips gracefully.

    Returns:
        URL of the sheet if successful, None otherwise.
    """
    import os
    from dotenv import load_dotenv
    load_dotenv()

    sheet_name = sheet_name or os.getenv("GOOGLE_SHEET_NAME", "Brevo GTM POC — Qualified Leads")
    credentials_path = credentials_path or os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH", "./credentials.json")

    if not Path(credentials_path).exists():
        logger.warning(f"Google Sheets credentials not found at {credentials_path}. Skipping sheet export.")
        return None

    try:
        import gspread
        from oauth2client.service_account import ServiceAccountCredentials

        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]

        creds = ServiceAccountCredentials.from_json_keyfile_name(credentials_path, scope)
        client = gspread.authorize(creds)

        # Open or create the sheet
        try:
            sh = client.open(sheet_name)
        except gspread.SpreadsheetNotFound:
            sh = client.create(sheet_name)
            sh.share(None, perm_type="anyone", role="reader")

        worksheet = sh.sheet1
        worksheet.clear()

        # Sort by priority
        priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        sorted_leads = sorted(leads, key=lambda l: priority_order.get(l.priority or "LOW", 3))

        # Write headers + rows
        data = [CSV_HEADERS]
        for lead in sorted_leads:
            data.append(lead_to_row(lead))

        worksheet.update("A1", data)

        url = f"https://docs.google.com/spreadsheets/d/{sh.id}"
        logger.info(f"Exported {len(sorted_leads)} leads to Google Sheet: {url}")
        return url

    except Exception as e:
        logger.error(f"Google Sheets export failed: {e}")
        return None
