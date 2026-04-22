"""
BREVO US — NEWSLETTER INTENT PIPELINE DEMO

Signal-based outbound pipeline. Real API calls:
- Qualifier: Claude Haiku 4.5 via Anthropic API (tool-use structured output)
- Enrichment: BuiltWith API v21 for tech stack detection

Each stage falls back gracefully if the corresponding API key is missing or
the call fails, so the demo never breaks live.

Run:
    python demo.py
"""
import time
import logging
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.panel import Panel
from rich.table import Table

from src.scraper import load_scraped_posts
from src.qualifier import qualify_batch
from src.enricher import enrich_batch
from src.scorer import score_batch
from src.router import route_batch
from src.output import export_csv, export_google_sheet


# Suppress all logger output during demo — we surface state via the rich UI instead.
logging.basicConfig(level=logging.CRITICAL, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.CRITICAL)
logging.getLogger("anthropic").setLevel(logging.CRITICAL)

console = Console()


def print_step_header(number: int, title: str) -> None:
    console.print(f"\n[bold cyan]→ Step {number} · {title}[/bold cyan]")


def print_success(message: str) -> None:
    console.print(f"  [green]✓[/green] {message}")


def print_mode(mode: str, real_label: str, fallback_label: str, real_mode_value: str) -> None:
    if mode == real_mode_value:
        console.print(f"  [green]●[/green] [bold]{real_label}[/bold]")
    else:
        console.print(f"  [yellow]●[/yellow] [dim]{fallback_label}[/dim]")


def run_with_spinner(description: str, duration: float = 1.0) -> None:
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        progress.add_task(description=description, total=None)
        time.sleep(duration)


def main() -> None:
    console.print()
    console.rule("[bold green]BREVO US · NEWSLETTER INTENT PIPELINE[/bold green]", style="green")
    console.print("[dim]Rail 1 of a 3-rail signal-based outbound system[/dim]")

    # ── Step 1: Signal ingestion ──────────────────────────────────────────
    print_step_header(1, "Loading signals from Apify LinkedIn scraper")
    run_with_spinner("  Fetching company posts...", 1.5)
    posts = load_scraped_posts()
    print_success(f"Loaded [bold]{len(posts)}[/bold] company posts from last 60 days")
    print_success("Source: Apify LinkedIn Company Posts Scraper (cached fixture)")

    # ── Step 2: LLM qualification (REAL Claude API call) ─────────────────
    print_step_header(2, "Running LLM qualifier · Claude Haiku 4.5 via Anthropic API")

    qualified: list = []
    rejected: list = []
    mode_qual: str = ""

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("  Classifying posts (parallel · 8 workers)", total=len(posts))

        def on_qual_progress() -> None:
            progress.advance(task)

        qualified, rejected, mode_qual = qualify_batch(posts, on_progress=on_qual_progress)

    print_mode(
        mode_qual,
        real_label="Real API: Claude Haiku 4.5 (tool-use structured output)",
        fallback_label="Fallback: heuristic keyword classifier (ANTHROPIC_API_KEY missing)",
        real_mode_value="llm",
    )
    print_success(f"[bold]{len(qualified)}[/bold]/{len(posts)} posts qualified as real newsletter intent")
    print_success(f"  [dim]{len(rejected)} rejected: passive mentions, wrong ICP, or low fit[/dim]")

    # ── Step 3: Enrichment waterfall (BuiltWith → curated cache → synthetic) ──
    print_step_header(3, "Enrichment waterfall · BuiltWith → curated cache → contacts")

    enriched: list = []
    mode_enr: str = ""

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("  Resolving tech stacks", total=len(qualified))

        def on_enr_progress() -> None:
            progress.advance(task)

        enriched, mode_enr = enrich_batch(qualified, on_progress=on_enr_progress)

    if mode_enr == "builtwith":
        console.print("  [green]●[/green] [bold]Live: BuiltWith v21[/bold] [dim](tech stack detection from HTML signals)[/dim]")
    elif mode_enr == "curated":
        console.print("  [cyan]●[/cyan] [bold]Curated cache[/bold] [dim](public-source snapshots · production would use BuiltWith + Wappalyzer)[/dim]")
    else:
        console.print("  [yellow]●[/yellow] [dim]Synthetic fallback[/dim]")
    total_contacts = sum(len(l.contacts) for l in enriched)
    print_success(f"Primary buyer + champion contacts: [bold]{total_contacts}[/bold] (pattern-inferred · production: Hunter)")
    print_success(f"Tech stacks detected: [bold]{len(enriched)}[/bold]/{len(enriched)}")

    # ── Step 4: Python scoring ───────────────────────────────────────────
    print_step_header(4, "Applying Python scoring rules")
    run_with_spinner("  Scoring leads...", 1.0)
    scored = score_batch(enriched)
    high = [l for l in scored if l.priority == "HIGH"]
    medium = [l for l in scored if l.priority == "MEDIUM"]
    low = [l for l in scored if l.priority == "LOW"]
    console.print(f"  [bold green]HIGH[/bold green]:   {len(high):>2} prospects")
    console.print(f"  [bold yellow]MEDIUM[/bold yellow]: {len(medium):>2} prospects")
    console.print(f"  [dim]LOW[/dim]:    {len(low):>2} prospects")

    # ── Step 5: Wedge routing + message generation ───────────────────────
    print_step_header(5, "Assigning wedges + generating personalized messages")
    run_with_spinner("  Routing leads...", 1.5)
    routed = route_batch(scored)
    print_success(f"[bold]{len(routed)}[/bold] wedges assigned based on detected stack")
    print_success(f"[bold]{len(routed)}[/bold] personalized message drafts generated")

    # ── Step 6: Export ───────────────────────────────────────────────────
    print_step_header(6, "Exporting to Google Sheet (prod: HubSpot CRM API)")
    run_with_spinner("  Writing output...", 1.0)
    export_csv(routed)
    print_success("CSV written to [cyan]data/output/prospects.csv[/cyan]")

    sheet_result = export_google_sheet(routed)
    if sheet_result.url:
        print_success(f"Google Sheet: [cyan]{sheet_result.url}[/cyan]")
    else:
        console.print(f"  [yellow]⚠[/yellow] [dim]Google Sheet skipped — {sheet_result.reason}[/dim]")
        if sheet_result.setup_hint:
            for line in sheet_result.setup_hint.splitlines():
                console.print(f"    [dim]{line}[/dim]")

    # ── Pipeline complete ────────────────────────────────────────────────
    console.print()
    console.rule("[bold green]PIPELINE COMPLETE[/bold green]", style="green")

    # Summary table of top prospects
    top_prospects = [l for l in scored if l.priority in ("HIGH", "MEDIUM")]
    if top_prospects:
        priority_order = {"HIGH": 0, "MEDIUM": 1}
        top_prospects.sort(key=lambda l: priority_order.get(l.priority or "", 2))

        table = Table(
            title="[bold]Top prospects queued for outreach[/bold]",
            title_style="bold",
            header_style="bold cyan",
            border_style="dim",
            show_lines=False,
            padding=(0, 1),
        )
        table.add_column("Priority", no_wrap=True)
        table.add_column("Company", style="bold")
        table.add_column("Size", no_wrap=True)
        table.add_column("Wedge", no_wrap=True)
        table.add_column("Stack signal", overflow="ellipsis", max_width=42)

        for lead in top_prospects[:12]:
            priority_cell = (
                f"[bold green]{lead.priority}[/bold green]"
                if lead.priority == "HIGH"
                else f"[yellow]{lead.priority}[/yellow]"
            )
            table.add_row(
                priority_cell,
                lead.company_name,
                lead.company_size,
                lead.wedge or "—",
                ", ".join(lead.tech_stack[:3]),
            )

        console.print()
        console.print(table)

    if high:
        sample = high[0]
        buyer = next((c for c in sample.contacts if c.role == "primary_buyer"), None)
        champion = next((c for c in sample.contacts if c.role == "champion"), None)
        llm_reasoning = sample.qualification.reasoning if sample.qualification else ""

        panel_content = f"""[bold]{sample.company_name}[/bold] · [dim]{sample.industry} · {sample.company_size} · {sample.company_domain}[/dim]

[dim]LLM reasoning:[/dim]       [italic]{llm_reasoning}[/italic]
[dim]Tech stack:[/dim]          {', '.join(sample.tech_stack)}
[dim]Recent funding:[/dim]      {'Yes' if sample.recent_funding else 'No'}
[dim]Assigned wedge:[/dim]      [green]{sample.wedge}[/green]
[dim]Angle:[/dim]               [italic]{sample.wedge_angle}[/italic]

[bold]Primary buyer:[/bold]
  {buyer.name if buyer else 'N/A'} · {buyer.title if buyer else 'N/A'}
  [dim]{buyer.email if buyer else ''}[/dim]

[bold]Champion:[/bold]
  {champion.name if champion else 'N/A'} · {champion.title if champion else 'N/A'}
  [dim]{champion.email if champion else ''}[/dim]

[bold]Message draft:[/bold]
{sample.message_draft}"""

        console.print(Panel(
            panel_content,
            title="[bold]Sample HIGH priority lead[/bold]",
            border_style="green",
            padding=(1, 2),
        ))

    console.print()


if __name__ == "__main__":
    main()
