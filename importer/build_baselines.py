"""Rebuild the `baselines` collection from `games`. Safe to re-run.

    python -m importer.build_baselines

Temporary stand-in: in Phase 3 a nightly Spark batch job replaces this
aggregation and recomputes baselines over the full dataset.
"""

from importer.pipelines import baselines_pipeline
from importer.rebuild import run

if __name__ == "__main__":
    run("baselines", baselines_pipeline())
