"""
Test script for Phase 4 — verifies MemoryStore and ToolRegistry work correctly.

Run: python test_phase4.py
"""

from rich.console import Console
from rich.rule import Rule

console = Console()

console.print(Rule("[bold]Phase 4 — Memory & Tools Test[/bold]"))


# ── Test 1: MemoryStore ────────────────────────────────────────────────────
console.print("\n[bold cyan]1. Testing MemoryStore...[/bold cyan]")
try:
    from src.memory.store import MemoryStore
    mem = MemoryStore()
    console.print(f"   [green]✓[/green] MemoryStore initialised ({mem.count()} docs in store)")

    doc_id = mem.add(
        "Web apps are faster to build and cheaper to maintain than native mobile apps for early-stage startups.",
        source="test",
    )
    console.print(f"   [green]✓[/green] Stored test document (id: {doc_id[:8]})")

    results = mem.retrieve("should I build a web app or mobile app?")
    console.print(f"   [green]✓[/green] Retrieved {len(results)} relevant docs")
    if results:
        console.print(f"   [dim]   Preview: {results[0][:80]}...[/dim]")
except Exception as e:
    console.print(f"   [red]✗ MemoryStore failed: {e}[/red]")


# ── Test 2: ToolRegistry ───────────────────────────────────────────────────
console.print("\n[bold cyan]2. Testing ToolRegistry...[/bold cyan]")
try:
    from src.tools.registry import registry

    tools = registry.list_tools()
    console.print(f"   [green]✓[/green] Registry loaded with {len(tools)} tools: {[t['name'] for t in tools]}")

    result = registry.run("calculator", expression="(100 * 1.2) + 50")
    console.print(f"   [green]✓[/green] Calculator: (100 * 1.2) + 50 = {result}")

    result = registry.run("file_reader", filename="nonexistent.txt")
    console.print(f"   [green]✓[/green] FileReader (missing file handled): {result[:60]}")

except Exception as e:
    console.print(f"   [red]✗ ToolRegistry failed: {e}[/red]")


console.print(Rule())
console.print("[bold green]Phase 4 test complete.[/bold green]")
console.print("[dim]If both sections show ✓, you're ready to run the full pipeline with memory.[/dim]\n")
