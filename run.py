"""
CLI runner — invoke the full decision graph from the command line.

Usage:
    python run.py "Should I migrate our monolith to microservices?"
    python run.py  (interactive mode — prompts for input)
"""

import sys
import uuid
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from src.graph.builder import build_graph, make_initial_state

console = Console()


def run(question: str) -> dict:
    session_id = str(uuid.uuid4())[:8]

    console.print(Rule(f"[bold]Decision Support Framework[/bold] · session {session_id}"))
    console.print(f"\n[bold cyan]Question:[/bold cyan] {question}\n")

    graph = build_graph(checkpointing=True)
    config = {"configurable": {"thread_id": session_id}}
    initial_state = make_initial_state(question, session_id)

    console.print("[dim]Running agents...[/dim]\n")

    with console.status("[bold green]Thinking...[/bold green]", spinner="dots"):
        final_state = graph.invoke(initial_state, config=config)

    # Save decision to memory
    try:
        from src.memory.store import MemoryStore
        mem = MemoryStore()
        mem.store_decision(session_id, final_state)
        console.print(f"[dim]Decision saved to memory (session {session_id})[/dim]\n")
    except Exception as e:
        console.print(f"[dim yellow]Memory save skipped: {e}[/dim yellow]\n")

    # Print results
    console.print(Rule("[bold green]RESULT[/bold green]"))

    console.print(Panel(
        final_state.get("recommendation", "No recommendation generated."),
        title="[bold]Recommendation[/bold]",
        border_style="green",
    ))

    score = final_state.get("confidence_score", 0.0)
    score_color = "green" if score >= 0.7 else "yellow" if score >= 0.5 else "red"
    console.print(
        f"\n[bold]Confidence:[/bold] [{score_color}]{score:.0%}[/{score_color}]  "
        f"— {final_state.get('confidence_explanation', '')}"
    )

    if final_state.get("weaknesses"):
        console.print("\n[bold yellow]Key weaknesses to consider:[/bold yellow]")
        for w in final_state["weaknesses"]:
            console.print(f"  • {w}")

    if final_state.get("errors"):
        console.print("\n[bold red]Errors during run:[/bold red]")
        for e in final_state["errors"]:
            console.print(f"  ✗ {e}")

    console.print(
        f"\n[dim]Agents: {' → '.join(t.split(':')[0] for t in final_state.get('agent_trace', []))}[/dim]"
    )
    console.print(Rule())
    return final_state


if __name__ == "__main__":
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
    else:
        console.print("[bold]Decision Support Framework[/bold] — Interactive Mode")
        question = console.input("\n[cyan]Enter your question or problem:[/cyan] ").strip()
        if not question:
            console.print("[red]No input provided. Exiting.[/red]")
            sys.exit(1)

    run(question)
