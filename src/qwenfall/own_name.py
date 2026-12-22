"""The name the app answers to. Every rule that steps over its name uses this one pattern."""

# Only the full name (the owner, 18 December 2026): "Qwen" alone is the model
# family, and it answers to no part of the name.
# `_hear_name` in audio/utterance.py turns what speech-to-text writes into it.
OWN_NAME = r"(?:qwen\s?fall)"
