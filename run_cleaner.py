"""
run_cleaner.py — CLI demo for AutoClean pipeline

Usage:
  python run_cleaner.py                          # uses bundled sample CSV
  python run_cleaner.py --file mydata.xlsx
  python run_cleaner.py --url https://example.com/data.csv
  python run_cleaner.py --file data.csv --missing drop --outliers remove
"""

import argparse, json, os, sys
from cleaner import auto_clean, export_cleaned, export_report

def parse_args():
    p = argparse.ArgumentParser(description="AutoClean — Intelligent Data Preprocessing Engine")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--file", help="Path to CSV / Excel / JSON file")
    group.add_argument("--url",  help="HTTP/HTTPS URL to dataset")
    p.add_argument("--missing",  choices=["smart","mean","drop"], default="smart",
                   help="Missing-value strategy (default: smart)")
    p.add_argument("--outliers", choices=["cap","remove"],         default="cap",
                   help="Outlier handling method (default: cap)")
    p.add_argument("--no-dedup", action="store_true",
                   help="Skip duplicate removal")
    p.add_argument("--out",      default="cleaned_output.csv",
                   help="Output file path (default: cleaned_output.csv)")
    p.add_argument("--report",   default="cleaning_report.json",
                   help="Report file path (default: cleaning_report.json)")
    return p.parse_args()


def print_banner():
    print("""
╔══════════════════════════════════════════════════════════╗
║        AutoClean — Intelligent Data Cleaning Engine      ║
║  Supports: CSV · Excel · JSON | File upload · URL       ║
╚══════════════════════════════════════════════════════════╝
""")

def print_summary(report):
    s = report["summary"]
    steps = report["steps_applied"]
    print("\n" + "═"*55)
    print("  CLEANING SUMMARY")
    print("═"*55)
    print(f"  Rows          : {s['rows_before']:>6} → {s['rows_after']:>6}  (-{s['rows_removed']})")
    print(f"  Missing values: {s['missing_before']:>6} → {s['missing_after']:>6}")
    print(f"  Duplicates    : {s['duplicates_removed']:>6} removed")
    print(f"  Time taken    : {report['duration_ms']} ms")
    print("═"*55)
    print(f"\n  Steps applied ({len(steps)} total):")
    for step in steps:
        print(f"    • {step}")
    print()


def main():
    print_banner()
    args = parse_args()

    # Determine source
    if args.file:
        source = args.file
        print(f"📂 Loading file: {args.file}")
    elif args.url:
        source = args.url
        print(f"🌐 Loading URL: {args.url}")
    else:
        # Use bundled sample dataset
        sample = os.path.join(os.path.dirname(__file__), "sample_messy_dataset.csv")
        if not os.path.exists(sample):
            print("❌ No source provided and sample dataset not found.")
            print("   Run: python run_cleaner.py --file <your_file>")
            sys.exit(1)
        source = sample
        print(f"📂 Using bundled sample dataset: {sample}")

    # Run pipeline
    print(f"\n⚙️  Configuration:")
    print(f"   Missing values : {args.missing}")
    print(f"   Outlier method : {args.outliers}")
    print(f"   Remove dupes   : {not args.no_dedup}\n")

    cleaned_df, report = auto_clean(
        source,
        missing_strategy=args.missing,
        outlier_method=args.outliers,
        remove_dups=not args.no_dedup,
    )

    # Save outputs
    export_cleaned(cleaned_df, args.out)
    export_report(report, args.report)

    print_summary(report)
    print(f"✅ Done! Cleaned file → {args.out}")
    print(f"✅ Report          → {args.report}\n")

    # Preview first 5 rows
    print("  CLEANED DATA PREVIEW (first 5 rows)")
    print("─"*55)
    print(cleaned_df.head().to_string(index=False))
    print()


if __name__ == "__main__":
    main()
