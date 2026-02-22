"""CLI interface for multi-agent-ops."""

from __future__ import annotations

import json
import logging

import click

from template_multi_agent_ops import __version__
from template_multi_agent_ops.agents.card import AgentCard
from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.config.settings import get_settings
from template_multi_agent_ops.config.topology import TopologyConfig
from template_multi_agent_ops.observability.metrics import SystemMetrics
from template_multi_agent_ops.observability.tracer import Tracer

logger = logging.getLogger(__name__)

# Module-level shared state for CLI commands
_registry = AgentRegistry()
_metrics = SystemMetrics()
_tracer = Tracer()


def _load_topology(path: str | None) -> None:
    """Load agents from topology file into registry."""
    if path is None:
        return
    try:
        topo = TopologyConfig.from_yaml(path)
        for agent_def in topo.agents:
            card = AgentCard(
                agent_id=agent_def.name,
                name=agent_def.name,
                description=agent_def.description,
                capabilities=agent_def.capabilities,
                endpoints=agent_def.endpoints,
                health_status="ready",
            )
            _registry.register(card)
            _metrics.register_agent(card.agent_id, card.name)
    except FileNotFoundError:
        click.echo(f"Topology file not found: {path}", err=True)


@click.group()
@click.version_option(version=__version__)
@click.option("--topology", "-t", default=None, help="Path to topology YAML file.")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging.")
def cli(topology: str | None, verbose: bool) -> None:
    """Multi-agent operations CLI."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    _load_topology(topology)


@cli.group()
def agents() -> None:
    """Manage and inspect agents."""


@agents.command("list")
def agents_list() -> None:
    """List all registered agents."""
    all_agents = _registry.all_agents()
    if not all_agents:
        click.echo("No agents registered. Use --topology to load a topology file.")
        return
    click.echo(f"Registered agents: {len(all_agents)}")
    click.echo("-" * 60)
    for card in all_agents:
        click.echo(f"  {card.name}")
        click.echo(f"    ID:           {card.agent_id}")
        click.echo(f"    Capabilities: {', '.join(card.capabilities) or 'none'}")
        click.echo(f"    Health:       {card.health_status}")
        click.echo(f"    Version:      {card.version}")


@agents.command("info")
@click.argument("name")
def agents_info(name: str) -> None:
    """Show detailed info for a specific agent."""
    card = _registry.find_by_name(name)
    if card is None:
        click.echo(f"Agent not found: {name}", err=True)
        raise SystemExit(1)
    click.echo(card.to_json())


@agents.command("health")
def agents_health() -> None:
    """Show health status of all agents."""
    summary = _registry.summary()
    click.echo("Agent health summary:")
    for status, count in sorted(summary.items()):
        click.echo(f"  {status}: {count}")


@cli.command()
@click.argument("task_type")
@click.option("--payload", "-p", default="{}", help="JSON payload for the task.")
@click.option("--priority", default="normal", type=click.Choice(["low", "normal", "high", "critical"]))
def task(task_type: str, payload: str, priority: str) -> None:
    """Submit a task to the system."""
    try:
        payload_dict = json.loads(payload)
    except json.JSONDecodeError as exc:
        click.echo(f"Invalid JSON payload: {exc}", err=True)
        raise SystemExit(1)

    click.echo(f"Task submitted: type={task_type}, priority={priority}")
    click.echo(f"Payload: {json.dumps(payload_dict, indent=2)}")
    click.echo("(Dry run -- connect to a running system for actual execution)")


@cli.command()
def status() -> None:
    """Show system status and metrics."""
    settings = get_settings()
    click.echo("System Status")
    click.echo("=" * 40)
    click.echo(f"  Agents registered: {_registry.count}")
    click.echo(f"  Tracing enabled:   {settings.tracing_enabled}")
    click.echo(f"  Task timeout:      {settings.task_timeout}s")
    click.echo(f"  Max retries:       {settings.max_retries}")
    click.echo(f"  Queue size:        {settings.queue_size}")

    sys_metrics = _metrics.summary()
    click.echo("\nMetrics:")
    for key, value in sys_metrics.items():
        click.echo(f"  {key}: {value}")


@cli.command()
@click.option("--limit", "-n", default=20, help="Number of recent traces to show.")
def trace(limit: int) -> None:
    """View recent traces."""
    spans = _tracer.recent_spans(limit)
    if not spans:
        click.echo("No traces recorded.")
        return
    click.echo(f"Recent traces ({len(spans)} spans):")
    click.echo("-" * 70)
    for span in spans:
        parent = span.parent_span_id[:8] if span.parent_span_id else "root"
        click.echo(
            f"  [{span.status}] {span.operation} "
            f"({span.duration_ms}ms) "
            f"trace={span.trace_id[:8]} "
            f"parent={parent}"
        )


@cli.command()
def topology() -> None:
    """Show agent topology."""
    all_agents = _registry.all_agents()
    if not all_agents:
        click.echo("No agents registered.")
        return

    click.echo("Agent Topology")
    click.echo("=" * 40)
    # Group by capabilities
    cap_map: dict[str, list[str]] = {}
    for card in all_agents:
        for cap in card.capabilities:
            cap_map.setdefault(cap, []).append(card.name)

    click.echo("\nCapability Map:")
    for cap, agent_names in sorted(cap_map.items()):
        click.echo(f"  {cap}:")
        for name in agent_names:
            click.echo(f"    - {name}")


if __name__ == "__main__":
    cli()
