"""Evaluate supplied LOCAL evidence; never manufacture external release approval."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def evaluate(junit):
    root = ET.parse(junit).getroot()
    suites = list(root.iter('testsuite'))
    counts = {key: sum(int(s.get(key, 0)) for s in suites) for key in ('tests', 'failures', 'errors', 'skipped')}
    passed = counts['tests'] > 0 and not any(counts[key] for key in ('failures', 'errors', 'skipped'))
    return {
        'decision': 'HOLD', 'local_suite': 'pass' if passed else 'fail', 'junit': counts,
        'scope': 'Synthetic local evidence only; not hosted staging or provider acceptance',
        'release_blockers': [
            'FXP-023–025: approved provider account, real binding and authentic delivery/cancellation/cost/refund evidence',
            'FXP-026: complete user/admin browser matrix on controlled staging',
            'FXP-027: hosted CI run, target TLS/callback verification and external mail acceptance',
            'FXP-028: target service monitoring and retained-data/key recovery rehearsal',
            'FXP-029: provider-backed end-to-end staging evidence and release review',
            'Owner credential rotation/key transition and legal/support/retention arrangements',
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--junit', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = evaluate(args.junit)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'decision': result['decision'], 'local_suite': result['local_suite']}))
    return 0 if result['local_suite'] == 'pass' else 2


if __name__ == '__main__':
    raise SystemExit(main())
