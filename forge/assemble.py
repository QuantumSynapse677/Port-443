"""Paper generation (owner: P1). Blueprint 4.1.

    python -m forge.assemble --bank data/bank.json --centres 500 --variants 2 --seed <hex> --out data/papers.json
"""
import argparse
import json
from pathlib import Path

from common import config
from common.schemas import Item, Papers
from forge.bank import BANK, load_bank

PAPERS = config.DATA / "papers.json"


def assemble(bank: list[Item], n_centres: int = config.N_CENTRES,
             variants: int = config.VARIANTS, seed: str = "") -> Papers:
    """One paper per centre and variant (0 = primary, 1 = backup), plus a random k_fp per centre.

    Hard rules: PER_TOPIC items per topic, listed topic by topic; at most SETTER_TARGET items
    from any setter; no duplicates; a centre's backup shares no item with its primary; each
    item in at most EXPOSURE_CAP papers per variant set.
    Fairness: expected score at every TCC_THETAS point within TCC_TOLERANCE of the target.
    The same bank and seed must give the same papers, so auditors can re-run it."""
    raise NotImplementedError("P1: quotas (3,2,2,2) per topic, least-used items first, then the repair loop")


def regenerate(papers: Papers, bank: list[Item], exclude_setters: frozenset[int] = frozenset(),
               exclude_items: frozenset[str] = frozenset()) -> Papers:
    """Rebuild only the papers that use an excluded setter or item; leave the rest unchanged."""
    raise NotImplementedError("P1")


if __name__ == "__main__":
    from forge.metrics import fairness_metrics

    ap = argparse.ArgumentParser(description="Generate distinct, difficulty-balanced papers.")
    ap.add_argument("--bank", type=Path, default=BANK)
    ap.add_argument("--centres", type=int, default=config.N_CENTRES)
    ap.add_argument("--variants", type=int, default=config.VARIANTS)
    ap.add_argument("--seed", default="")
    ap.add_argument("--out", type=Path, default=PAPERS)
    args = ap.parse_args()
    bank = load_bank(args.bank)
    papers = assemble(bank, args.centres, args.variants, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(papers), encoding="utf-8")
    metrics = fairness_metrics(papers, bank)
    (args.out.parent / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"wrote {len(papers['centres'])} centres to {args.out}; metrics: {metrics}")
