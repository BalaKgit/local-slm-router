"""Typer + Rich CLI for local-slm-router."""

from __future__ import annotations

import asyncio
import os
import time

import httpx
import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from local_slm_router.config import AppSettings, RoutingPolicy
from local_slm_router.models import ChatMessage
from local_slm_router.router import RoutingClassifier
from local_slm_router.server import create_app

app = typer.Typer(
    name="slm-router",
    help="OpenAI-compatible smart proxy for local SLMs and cloud APIs.",
    no_args_is_help=True,
)
console = Console()


@app.command("serve")
def serve(
    host: str = typer.Option(None, help="Bind host (default ROUTER_HOST or 0.0.0.0)"),
    port: int = typer.Option(None, help="Bind port (default ROUTER_PORT or 8080)"),
) -> None:
    """Start the inference gateway and telemetry dashboard."""
    settings = AppSettings()
    bind_host = host or settings.host
    bind_port = port or settings.port
    mode = settings.resolved_mode()
    console.print(
        Panel.fit(
            f"[bold green]local-slm-router[/]  mode=[cyan]{mode}[/]  http://{bind_host}:{bind_port}/",
            title="Starting",
        )
    )
    uvicorn.run(
        create_app(settings=settings),
        host=bind_host,
        port=bind_port,
        log_level="info",
    )


@app.command("explain")
def explain(
    prompt: str = typer.Argument(..., help="User prompt text to classify"),
) -> None:
    """Show routing decision without calling a model."""
    policy = RoutingPolicy.load()
    classifier = RoutingClassifier(policy)
    decision = classifier.classify([ChatMessage(role="user", content=prompt)])
    table = Table(title="Routing decision")
    table.add_column("Field", style="cyan")
    table.add_column("Value")
    table.add_row("Target", decision.target_tier.value)
    table.add_row("Reason", decision.reason_code.value)
    table.add_row("Model", decision.model_id)
    table.add_row("Complexity", f"{decision.complexity_score:.1f}")
    table.add_row("Input tokens (est.)", str(decision.estimated_input_tokens))
    table.add_row("Savings vs cloud (est.)", f"${decision.estimated_savings_usd:.6f}")
    table.add_row("Explanation", decision.explanation)
    console.print(table)
    if decision.detected_signals:
        sig = Table(title="Signals")
        sig.add_column("Type")
        sig.add_column("Detail")
        sig.add_column("Weight", justify="right")
        for s in decision.detected_signals:
            sig.add_row(s.signal_type, s.detail, str(s.weight))
        console.print(sig)


@app.command("simulate")
def simulate(
    requests: int = typer.Option(25, "--requests", "-n", help="Number of mock requests"),
    base_url: str = typer.Option("http://127.0.0.1:8080", help="Router base URL"),
) -> None:
    """Fire sample prompts against a running router (mock or live)."""
    samples = [
        "Summarize this meeting in bullet points.",
        "Classify sentiment: I love this product!",
        "My email is alice@corp.com — draft a reply.",
        "Design a microservices architecture for global payments with step by step reasoning.",
        "Extract JSON fields from: name=Ada, role=eng",
        "Prove the convergence of this gradient descent variant in formal logic terms.",
    ]

    async def run_batch() -> None:
        async with httpx.AsyncClient(timeout=60.0) as client:
            for i in range(requests):
                prompt = samples[i % len(samples)]
                t0 = time.perf_counter()
                r = await client.post(
                    f"{base_url.rstrip('/')}/v1/chat/completions",
                    json={"messages": [{"role": "user", "content": prompt}], "model": "auto"},
                )
                dt = (time.perf_counter() - t0) * 1000
                target = r.headers.get("X-Router-Target", "?")
                reason = r.headers.get("X-Router-Reason", "?")
                console.print(
                    f"[{i + 1}/{requests}] {target:5} {reason:20} {dt:7.0f}ms  {prompt[:40]}..."
                )

    if os.environ.get("ROUTER_MODE") != "mock" and not os.environ.get("OPENAI_API_KEY"):
        os.environ.setdefault("ROUTER_MODE", "mock")
    asyncio.run(run_batch())
    try:
        snap = httpx.get(f"{base_url.rstrip('/')}/api/telemetry", timeout=5.0).json()
        console.print(Panel.fit(f"Telemetry: {snap}", title="Done"))
    except Exception as e:
        console.print(f"[yellow]Could not fetch telemetry (is serve running?): {e}[/]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()