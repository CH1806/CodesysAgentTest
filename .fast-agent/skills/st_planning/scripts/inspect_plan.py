import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--case",
        required=True,
        help="Case name, for example ARRAY_TREND",
    )
    parser.add_argument(
        "--plan-dir",
        default=None,
        help="Directory containing <CASE_NAME>.plan files. "
             "If omitted, uses skill references/st_case_plan/oscat_english.",
    )

    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    skill_dir = script_dir.parent

    if args.plan_dir:
        plan_dir = Path(args.plan_dir).resolve()
    else:
        plan_dir = (
            skill_dir
            / "references"
            / "st_case_plan"
            / "oscat_english"
        )

    plan_path = plan_dir / f"{args.case}.plan"

    if plan_path.exists():
        print(f"FOUND: {plan_path}")
        print()
        print(plan_path.read_text(encoding="utf-8")[:2000])
    else:
        print(f"MISSING: {plan_path}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
