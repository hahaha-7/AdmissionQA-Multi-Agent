"""Run the frozen-plan phase-3 replay in a fresh directory without editing code."""
from pathlib import Path
import argparse,sys
import verify_evidence_phase3 as replay

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','run'])
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args();replay.R=args.output_dir.resolve()
    if args.mode=='prepare':
        replay.R.mkdir(parents=True,exist_ok=False)
        replay.prepare()
    else:replay.run()
