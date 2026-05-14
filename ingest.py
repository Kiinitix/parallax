"""
ingest.py — feed your own data into the memory store.

Supports:
  - Text files (.txt, .md)
  - PDF files (.pdf)
  - Web URLs (fetches and strips HTML)
  - Raw text strings
  - Entire folders

Usage:
    python ingest.py --file path/to/document.txt
    python ingest.py --file path/to/report.pdf
    python ingest.py --url https://example.com/article
    python ingest.py --folder data/documents/
    python ingest.py --text "Your raw text here" --source "manual-note"
    python ingest.py --list          # show everything currently in memory
    python ingest.py --clear         # wipe the memory store (asks for confirmation)
"""

import argparse
import sys
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.prompt import Confirm

console = Console()


def ingest_text(text: str, source: str, chunk_size: int = 1000) -> int:
    """Split text into chunks and store each one. Returns number of chunks stored."""
    from src.memory.store import MemoryStore
    mem = MemoryStore()

    # Simple paragraph-aware chunking
    chunks = _chunk_text(text, chunk_size)
    for i, chunk in enumerate(chunks):
        if chunk.strip():
            mem.add(chunk, source=source, metadata={"chunk": i, "total_chunks": len(chunks)})

    return len(chunks)


def _chunk_text(text: str, max_chars: int = 1000) -> list[str]:
    """Split on paragraphs, keeping chunks under max_chars."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) > max_chars and current:
            chunks.append(current.strip())
            current = para
        else:
            current += "\n\n" + para if current else para
    if current:
        chunks.append(current.strip())
    return chunks or [text]


def ingest_file(path: str) -> None:
    p = Path(path)
    if not p.exists():
        console.print(f"[red]File not found: {path}[/red]")
        return

    console.print(f"Ingesting [bold]{p.name}[/bold]...")

    if p.suffix.lower() == ".pdf":
        text = _read_pdf(p)
    elif p.suffix.lower() in (".txt", ".md", ".rst", ".csv", ".json", ".yaml", ".yml"):
        text = p.read_text(encoding="utf-8", errors="ignore")
    else:
        console.print(f"[yellow]Unsupported file type: {p.suffix} — trying as plain text[/yellow]")
        text = p.read_text(encoding="utf-8", errors="ignore")

    if not text.strip():
        console.print(f"[red]No text extracted from {p.name}[/red]")
        return

    n = ingest_text(text, source=str(p.name))
    console.print(f"[green]✓[/green] {p.name} → {n} chunks stored")


def _read_pdf(path: Path) -> str:
    try:
        import pypdf
        reader = pypdf.PdfReader(str(path))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except ImportError:
        console.print("[yellow]pypdf not installed. Run: pip install pypdf[/yellow]")
        return ""
    except Exception as e:
        console.print(f"[red]PDF read error: {e}[/red]")
        return ""


def ingest_url(url: str) -> None:
    console.print(f"Fetching [bold]{url}[/bold]...")
    try:
        import urllib.request
        import html.parser

        class _StripHTML(html.parser.HTMLParser):
            def __init__(self):
                super().__init__()
                self.text = []
                self._skip = False
            def handle_starttag(self, tag, attrs):
                if tag in ("script", "style", "nav", "footer", "header"):
                    self._skip = True
            def handle_endtag(self, tag):
                if tag in ("script", "style", "nav", "footer", "header"):
                    self._skip = False
            def handle_data(self, data):
                if not self._skip and data.strip():
                    self.text.append(data.strip())

        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html_content = resp.read().decode("utf-8", errors="ignore")

        parser = _StripHTML()
        parser.feed(html_content)
        text = " ".join(parser.text)

        if not text.strip():
            console.print("[red]No text extracted from URL[/red]")
            return

        source = url.split("//")[-1].split("/")[0]  # use domain as source
        n = ingest_text(text, source=source)
        console.print(f"[green]✓[/green] {url} → {n} chunks stored")

    except Exception as e:
        console.print(f"[red]URL fetch error: {e}[/red]")


def ingest_folder(folder: str) -> None:
    p = Path(folder)
    if not p.is_dir():
        console.print(f"[red]Not a directory: {folder}[/red]")
        return

    files = [f for f in p.rglob("*") if f.is_file() and f.suffix.lower()
             in (".txt", ".md", ".pdf", ".rst", ".csv")]

    if not files:
        console.print(f"[yellow]No supported files found in {folder}[/yellow]")
        return

    console.print(f"Found {len(files)} files in [bold]{folder}[/bold]")
    for f in files:
        ingest_file(str(f))


def list_memory() -> None:
    from src.memory.store import MemoryStore
    mem = MemoryStore()
    count = mem.count()
    console.print(f"\n[bold]Memory store:[/bold] {count} documents\n")

    if count == 0:
        console.print("[dim]Empty — run ingest.py to add data.[/dim]")
        return

    # Show distinct sources
    results = mem._collection.get(include=["metadatas"])
    sources = {}
    for meta in results["metadatas"]:
        src = meta.get("source", "unknown")
        sources[src] = sources.get(src, 0) + 1

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Source", style="dim")
    table.add_column("Chunks", justify="right")
    for src, cnt in sorted(sources.items(), key=lambda x: -x[1]):
        table.add_row(src, str(cnt))
    console.print(table)


def clear_memory() -> None:
    if not Confirm.ask("[red]This will delete ALL stored memory. Are you sure?[/red]"):
        console.print("Cancelled.")
        return
    from src.memory.store import MemoryStore
    MemoryStore().clear()
    console.print("[green]✓ Memory store cleared.[/green]")


def main():
    parser = argparse.ArgumentParser(description="Ingest data into the decision support memory store")
    parser.add_argument("--file",   help="Path to a file (.txt .md .pdf)")
    parser.add_argument("--url",    help="URL to fetch and ingest")
    parser.add_argument("--folder", help="Folder to ingest all supported files from")
    parser.add_argument("--text",   help="Raw text string to ingest")
    parser.add_argument("--source", default="manual", help="Source label for --text (default: manual)")
    parser.add_argument("--list",   action="store_true", help="List everything in memory")
    parser.add_argument("--clear",  action="store_true", help="Wipe the memory store")
    args = parser.parse_args()

    if args.list:
        list_memory()
    elif args.clear:
        clear_memory()
    elif args.file:
        ingest_file(args.file)
    elif args.url:
        ingest_url(args.url)
    elif args.folder:
        ingest_folder(args.folder)
    elif args.text:
        n = ingest_text(args.text, source=args.source)
        console.print(f"[green]✓[/green] Stored in {n} chunk(s)")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()