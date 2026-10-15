"""Label-free ablation of ranking, with a shared candidate/evidence acquisition cost."""


def orders(investigation, commits):
    positions = {sha: i for i, sha in enumerate(commits)}

    def tie(s):
        return s.commit, s.path, s.function or "", s.id

    recency = sorted(
        investigation.suspects, key=lambda s: (-positions[s.commit], s.path, s.function or "", s.id)
    )
    # Preserve exactly the observed overlap tiers, discard STATIC_CALLS relevance.
    # Shared same-source identity checks are held constant in this ablation.
    coverage = sorted(
        investigation.suspects,
        key=lambda s: (s.tier if s.tier <= 2 else 4, -len(s.covered_changed_lines), *tie(s)),
    )
    return {"recency": recency, "coverage": coverage, "graph": investigation.suspects}
