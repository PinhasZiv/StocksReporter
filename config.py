"""
Configuration management
API keys are loaded from .env file, never stored in config.json
"""
import json
import os

CONFIG_FILE = "config.json"



def load_env():
    """
    Parse .env file and return all key=value pairs as a dict.
    Also merges in os.environ for any matching keys.
    """
    env = {}
    env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    env[key.strip()] = value.strip().strip('"').strip("'")
    # Also pick up from shell environment (shell vars override .env)
    for key in ("CLAUDE_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
                "OLLAMA_URL", "OLLAMA_MODEL"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def load_env_key():
    """Backwards-compat: return just the Claude/Anthropic API key."""
    env = load_env()
    return env.get("CLAUDE_API_KEY") or env.get("ANTHROPIC_API_KEY") or ""


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
    else:
        raise FileNotFoundError(f"Config file '{CONFIG_FILE}' not found.")

    config["anthropic_api_key"] = load_env_key()
    return config


def save_config(config):
    safe = {k: v for k, v in config.items() if k != "anthropic_api_key"}
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(safe, f, ensure_ascii=False, indent=2)
