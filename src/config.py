"""Central configuration loader — reads all YAML configs and .env"""

import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent.parent
CONFIG_DIR = ROOT / "config"


def _load(filename: str) -> dict:
    with open(CONFIG_DIR / filename, "r") as f:
        return yaml.safe_load(f)


class Config:
    def __init__(self):
        self.agents = _load("agents.yaml")
        self.graph = _load("graph.yaml")
        self.memory = _load("memory.yaml")
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        self.chroma_persist_dir = os.getenv(
            "CHROMA_PERSIST_DIR", str(ROOT / "data" / "chroma")
        )

    def get_agent_config(self, agent_name: str) -> dict:
        defaults = self.agents.get("defaults", {})
        agent = self.agents["agents"].get(agent_name, {})
        return {**defaults, **agent}


# Singleton
cfg = Config()
