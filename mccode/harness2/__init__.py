"""Harness² — recursive agent harnessing for McCode.

Port of the method in "Harness²: Recursive Agent Harnessing for an Open World"
(arXiv:2610.14224, reference repo at reference/harness2/). An agent's harness —
the always-on instructions, skills, subagent specs, helper scripts and tool-loop
hooks around a frozen model — is treated as the trainable surface. Each tasked
run refines it through contrastive Propose–Probe–Compose steps, and a per-domain
experience library carries adopted harnesses and evidence-supported lessons to
the next task. No scores or ground truth enter the loop anywhere.
"""

from .engine import run_task, settings

__all__ = ['run_task', 'settings']
