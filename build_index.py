#!/usr/bin/env python3
"""
Build a spaCy context-lookup index from a sentences corpus.

Usage:
    # GPU (auto-detect):
    python build_index.py --sentences=corpus.txt --lang=de

    # Force GPU (RTX 4060 Ti — set LD_LIBRARY_PATH first if CUDA not in system path):
    LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12 python build_index.py --sentences=corpus.txt --lang=de --gpu

    # CPU only:
    python build_index.py --sentences=corpus.txt --lang=de --cpu

    # Quick test on first 50k sentences:
    python build_index.py --sentences=corpus.txt --lang=de --max-sentences=50000
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from modules.morphology.index_builder import build

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def main():
    parser = argparse.ArgumentParser(
        description="Build spaCy context lookup index from a sentences corpus.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--sentences", required=True, metavar="FILE",
                        help="Sentences corpus (index<TAB>sentence or plain sentence per line)")
    parser.add_argument("--lang", required=True, metavar="CODE",
                        help="Language ISO code: de, ru, en …")
    parser.add_argument("--output", metavar="FILE",
                        help="Output JSON path (default: data/<lang>_spacy_index.json)")
    parser.add_argument("--batch-size", type=int, default=1000, metavar="N",
                        help="Sentences per spaCy batch (default: 1000)")
    parser.add_argument("--max-sentences", type=int, default=0, metavar="N",
                        help="Stop after N sentences (0 = all, useful for testing)")

    gpu_group = parser.add_mutually_exclusive_group()
    gpu_group.add_argument("--gpu", dest="gpu", action="store_true", default=None,
                           help="Force GPU (cupy must be installed)")
    gpu_group.add_argument("--cpu", dest="gpu", action="store_false",
                           help="Force CPU even if GPU is available")

    args = parser.parse_args()

    output = args.output or str(Path(__file__).parent / "data" / f"{args.lang}_spacy_index.json")
    use_gpu = args.gpu if args.gpu is not None else True  # auto-detect by default

    print(f"\n  lang        : {args.lang}")
    print(f"  sentences   : {args.sentences}")
    print(f"  output      : {output}")
    print(f"  batch-size  : {args.batch_size}")
    print(f"  max-sent    : {args.max_sentences or 'all'}")
    print(f"  gpu         : {'auto' if args.gpu is None else ('yes' if args.gpu else 'no')}")
    print()

    build(
        sentences_path=args.sentences,
        lang=args.lang,
        output_path=output,
        batch_size=args.batch_size,
        max_sentences=args.max_sentences,
        use_gpu=use_gpu,
    )


if __name__ == "__main__":
    main()
