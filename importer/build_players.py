"""Rebuild the `players` collection from `games`. Safe to re-run.

    python -m importer.build_players
"""

from importer.pipelines import players_pipeline
from importer.rebuild import run

if __name__ == "__main__":
    run("players", players_pipeline())
