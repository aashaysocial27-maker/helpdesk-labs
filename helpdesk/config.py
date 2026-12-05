"""Course-wide settings. Learners can change these in a notebook cell."""
import os

# Default Claude model for the labs. Claude Haiku 5.5 is a cheaper alternative
# (see the "compare models" stretch task in Lab 01).
DEFAULT_CLAUDE_MODEL = os.environ.get("HELPDESK_CLAUDE_MODEL", "claude-opus-5-5")
DEFAULT_OLLAMA_MODEL = os.environ.get("HELPDESK_OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")

# USD per million tokens (input, output), for prompts of 100K tokens or fewer.
# Taken from Anthropic's model documentation in December 2026. Prices change:
# check https://claude.com/pricing before quoting them to anyone.
PRICES_PER_MTOK = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

FALLBACK_ANSWER = "I don't have that information. Please contact PowerCo on 0800 123 456."
