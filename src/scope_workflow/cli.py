"""Run one pre-annotated question against the frozen offline evidence database."""
import argparse
import json
from pathlib import Path
from .runner import run_question
from .evidence import EvidenceStore


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True)
    parser.add_argument('--knowledge',required=True)
    parser.add_argument('--output')
    args=parser.parse_args()
    item=json.loads(Path(args.input).read_text(encoding='utf-8'))
    result=run_question(item,EvidenceStore(args.knowledge))
    if args.output:Path(args.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(result['response']['answer'])


if __name__=='__main__':main()
