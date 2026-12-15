"""GeoData QA Toolbox: rule-driven quality checks for GIS asset data."""
from .engine import QAResult, run_qa
from .model import Feature, Issue, Layer
from .rules import RulesError, load_rules, validate_rules

__version__ = "1.0.0"
__all__ = ["run_qa", "QAResult", "Feature", "Issue", "Layer", "load_rules", "validate_rules", "RulesError"]
