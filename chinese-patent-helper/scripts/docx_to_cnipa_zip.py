"""Convert supported CNIPA template DOCX documents into electronic filing ZIPs."""

import argparse
from pathlib import Path
import sys

from build_filing import build


def main():
    parser = argparse.ArgumentParser(description="从五书模板 DOCX 生成 CNIPA 电子申请 XML ZIP")
    parser.add_argument("docx", type=Path)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    return build(args.docx, zip_path=args.zip, docx_only_input=True)


if __name__ == "__main__":
    sys.exit(main())
