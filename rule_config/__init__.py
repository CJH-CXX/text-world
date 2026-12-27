"""Domain rule configuration and explicit confirmation (V031 experiment)."""
from .preview import SCHEMA, inspect_sources, preview_rule, verify_candidate
__all__=['SCHEMA','inspect_sources','preview_rule','verify_candidate']

from .commit import commit_rule
__all__.append('commit_rule')
