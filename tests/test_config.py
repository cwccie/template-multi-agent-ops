"""Tests for configuration: settings and topology."""

from __future__ import annotations

import os
import tempfile

from template_multi_agent_ops.config.settings import Settings, get_settings, reset_settings
from template_multi_agent_ops.config.topology import TopologyConfig


class TestSettings:
    """Tests for system settings."""

    def test_default_settings(self) -> None:
        settings = Settings()
        assert settings.max_retries == 3
        assert settings.task_timeout == 300.0
        assert settings.queue_size == 100
        assert settings.tracing_enabled is True
        assert settings.metrics_interval == 60

    def test_settings_from_env(self) -> None:
        os.environ["MULTIAGENT_MAX_RETRIES"] = "5"
        os.environ["MULTIAGENT_TASK_TIMEOUT"] = "60.0"
        try:
            settings = Settings.from_env()
            assert settings.max_retries == 5
            assert settings.task_timeout == 60.0
        finally:
            del os.environ["MULTIAGENT_MAX_RETRIES"]
            del os.environ["MULTIAGENT_TASK_TIMEOUT"]

    def test_get_settings_singleton(self) -> None:
        reset_settings()
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
        reset_settings()


class TestTopology:
    """Tests for topology configuration."""

    def test_from_dict(self) -> None:
        topo = TopologyConfig.from_dict({
            "agents": [
                {"name": "scanner", "capabilities": ["scan", "report"]},
                {"name": "analyzer", "capabilities": ["analyze"]},
            ],
        })
        assert len(topo.agents) == 2
        assert topo.get_agent("scanner") is not None
        assert topo.get_agent("nonexistent") is None

    def test_all_capabilities(self) -> None:
        topo = TopologyConfig.from_dict({
            "agents": [
                {"name": "a", "capabilities": ["scan", "report"]},
                {"name": "b", "capabilities": ["analyze", "report"]},
            ],
        })
        caps = topo.all_capabilities()
        assert caps == {"scan", "report", "analyze"}

    def test_yaml_roundtrip(self) -> None:
        topo = TopologyConfig.from_dict({
            "agents": [
                {"name": "scanner", "capabilities": ["scan"], "queue_size": 50},
            ],
        })
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            path = f.name
        topo.to_yaml(path)
        loaded = TopologyConfig.from_yaml(path)
        assert len(loaded.agents) == 1
        assert loaded.agents[0].name == "scanner"
        assert loaded.agents[0].queue_size == 50
        os.unlink(path)

    def test_from_yaml_file_not_found(self) -> None:
        import pytest
        with pytest.raises(FileNotFoundError):
            TopologyConfig.from_yaml("/nonexistent/path.yaml")
