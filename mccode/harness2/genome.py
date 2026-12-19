"""Active evolution-genome overlay for Harness² trees."""
from __future__ import annotations

from . import surface


def configured_genome(cfg):
    harness = cfg.get('harness2') if isinstance(cfg, dict) else {}
    if not isinstance(harness, dict):
        return None
    genome = harness.get('active_genome') or harness.get('evolution_genome')
    return genome if isinstance(genome, dict) else None


def apply_genome(tree, genome):
    """Merge an inspectable genome overlay into a harness tree.

    Overlay files must live on the normal Harness² editable surface, so promotion
    cannot smuggle instructions into places the engine does not know how to use.
    """
    if not isinstance(genome, dict):
        return tree
    overlays = genome.get('overlays') or genome.get('components') or {}
    if not isinstance(overlays, dict):
        raise ValueError('Evolution genome overlays must be an object')
    merged = dict(tree)
    for rel, content in overlays.items():
        rel = surface.normalize_rel(rel)
        if not surface.is_allowed(rel):
            raise ValueError('Evolution genome contains off-surface harness path: ' + str(rel))
        merged[rel] = str(content)
    surface.autotrigger(merged)
    surface.validate(merged)
    return merged


def apply_configured(tree, cfg):
    genome = configured_genome(cfg or {})
    return apply_genome(tree, genome) if genome else tree
