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


class SheetExportResult:
    """Result of a Sheets export attempt. Holds either the URL or a reason."""
    def __init__(self, url: str | None = None, reason: str | None = None, setup_hint: str | None = None):
        self.url = url
        self.reason = reason  # Short reason for skip/failure
        self.setup_hint = setup_hint  # Multi-line actionable instructions if applicable


def _read_service_account_email(credentials_path: str) -> str:
    """Extracts the client_email from a service account JSON file."""
    import json
    try:
        with open(credentials_path) as f:
            return json.load(f).get("client_email", "<service account>")
    except Exception:
        return "<service account>"


def export_google_sheet(
    leads: list[Lead],
    sheet_name: str = None,
    credentials_path: str = None,
) -> SheetExportResult:
    """Exports leads to Google Sheets.

    Service accounts have no Drive storage quota, so the sheet MUST be created
    manually by a human user and shared with the service account's email
    (Editor access). This function opens the sheet by name and writes to it.

    Returns:
        SheetExportResult with either .url set, or .reason + optional .setup_hint.
    """
    import os
    from dotenv import load_dotenv
    load_dotenv()

    sheet_name = sheet_name or os.getenv("GOOGLE_SHEET_NAME", "Brevo GTM POC — Qualified Leads")
    credentials_path = credentials_path or os.getenv("GOOGLE_SHEETS_CREDENTIALS_PATH", "./credentials.json")

    if not Path(credentials_path).exists():
        return SheetExportResult(reason=f"credentials.json not found at {credentials_path}")

    try:
        import gspread
        from oauth2client.service_account import ServiceAccountCredentials

        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = ServiceAccountCredentials.from_json_keyfile_name(credentials_path, scope)
        client = gspread.authorize(creds)

        try:
            sh = client.open(sheet_name)
        except gspread.SpreadsheetNotFound:
            sa_email = _read_service_account_email(credentials_path)
            hint = (
                f"Sheet named '{sheet_name}' not found.\n"
                f"One-time setup (service accounts can't create sheets — no Drive quota):\n"
                f"  1. Create an empty Google Sheet named exactly: {sheet_name}\n"
                f"  2. Click Share → add this email as Editor: {sa_email}\n"
                f"  3. Re-run python demo.py"
            )
            return SheetExportResult(reason="sheet not found", setup_hint=hint)

        worksheet = sh.sheet1
        worksheet.clear()

        priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        sorted_leads = sorted(leads, key=lambda l: priority_order.get(l.priority or "LOW", 3))

        data = [CSV_HEADERS]
        for lead in sorted_leads:
            data.append(lead_to_row(lead))
        worksheet.update("A1", data)

        url = f"https://docs.google.com/spreadsheets/d/{sh.id}"
        logger.info(f"Exported {len(sorted_leads)} leads to Google Sheet: {url}")
        return SheetExportResult(url=url)

    except Exception as e:
        error_msg = str(e)
        # Storage quota error = user tried the old auto-create path, or permissions issue
        if "storage quota" in error_msg.lower() or "403" in error_msg:
            sa_email = _read_service_account_email(credentials_path)
            hint = (
                f"Sheet access denied (403).\n"
                f"Verify the sheet '{sheet_name}' is shared with: {sa_email} as Editor."
            )
            return SheetExportResult(reason="access denied", setup_hint=hint)
        return SheetExportResult(reason=f"API error: {error_msg[:120]}")
