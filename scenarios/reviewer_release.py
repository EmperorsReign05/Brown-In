"""Generate or verify the bundled, read-only Division example."""

import argparse
import json
from pathlib import Path

from api.division_screen import DivisionInputs, screen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    target = Path(__file__).resolve().parents[1] / 'web/src/saved-division.json'
    business = screen(DivisionInputs())
    payload = {'source_fingerprint': business['source_fingerprint'], 'business': business}
    encoded = json.dumps(payload, indent=2, allow_nan=False) + '\n'
    if args.verify:
        if target.read_text(encoding='utf-8') != encoded:
            raise SystemExit('Bundled Division example differs from the calculation')
        print('Bundled Division example reproduced')
    else:
        target.write_text(encoded, encoding='utf-8')


if __name__ == '__main__':
    main()
