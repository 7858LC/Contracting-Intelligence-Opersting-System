"""Seed or refresh a demo tenant from a profile JSON file.

Usage (from apps/api, venv active, DATABASE_URL pointing at the target DB):

    # 1. Check the profile parses and its cross-references resolve (no DB).
    python scripts/seed_demo_tenant.py PROFILE.json --validate-only

    # 2. Upsert the tenant, owner login and reference data (no AI calls).
    DEMO_OWNER_PASSWORD=... python scripts/seed_demo_tenant.py PROFILE.json

    # 3. Same, then run the real analysis/bid/simulation pipelines through
    #    Claude and store their genuine output (needs ANTHROPIC_API_KEY).
    python scripts/seed_demo_tenant.py PROFILE.json --run-ai

Rerunning is safe: rows update in place, and AI jobs that already completed
are skipped unless --rerun-ai. A tenant is only touched if it was created by
this script (demo marker in Tenant.settings) — a real tenant whose slug
collides with the profile is refused.

Profiles built from a real company's data must stay out of git (this repo is
public): keep them in scripts/demo_profiles/private/, which is gitignored.
The owner password is read from DEMO_OWNER_PASSWORD, or prompted for; leave
the prompt blank to keep an existing owner's password unchanged.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

sys.path.insert(0, ".")

from pydantic import ValidationError  # noqa: E402

from cios.demo.profile import load_profile  # noqa: E402


def _summarize(profile) -> str:
    return (
        f"tenant '{profile.tenant.slug}' ({profile.tenant.name}, plan={profile.tenant.plan}): "
        f"{len(profile.capabilities)} capabilities, {len(profile.past_performance)} past "
        f"performance, {len(profile.competitors)} competitors, {len(profile.opportunities)} "
        f"opportunities, {len(profile.bid_decisions)} bid decisions, "
        f"{len(profile.simulations)} simulations"
    )


async def _main(args: argparse.Namespace) -> int:
    from cios.demo.seeder import DemoSeedError, run_ai_pipelines, seed_reference_data

    profile = load_profile(args.profile)
    password = os.environ.get("DEMO_OWNER_PASSWORD")
    if password is None and sys.stdin.isatty():
        password = getpass.getpass("Demo owner password (blank = keep existing): ") or None

    try:
        report = await seed_reference_data(profile, password, rerun_ai=args.rerun_ai)
    except DemoSeedError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1

    verb = "Created" if report.tenant_created else "Refreshed"
    print(f"{verb} demo tenant {report.tenant_id} — owner {profile.owner.email.lower()}")
    for table in sorted(set(report.created) | set(report.updated)):
        print(f"  {table}: {report.created[table]} created, {report.updated[table]} updated")

    if not report.ai_jobs:
        print("No AI jobs pending.")
        return 0
    if not args.run_ai:
        print(f"{len(report.ai_jobs)} AI job(s) pending — rerun with --run-ai to execute them.")
        return 0

    await run_ai_pipelines(report, on_progress=lambda m: print(f"  {m}", flush=True))
    failed = [r for r in report.ai_results if r[2] != "completed"]
    print(f"AI pipelines: {len(report.ai_results) - len(failed)} completed, {len(failed)} not.")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("profile", help="Path to a demo profile JSON file")
    parser.add_argument("--validate-only", action="store_true", help="Parse and check; no DB")
    parser.add_argument("--run-ai", action="store_true", help="Run pending AI pipelines")
    parser.add_argument(
        "--rerun-ai", action="store_true", help="Re-run AI jobs even if already completed"
    )
    args = parser.parse_args()
    if args.rerun_ai:
        args.run_ai = True

    try:
        profile = load_profile(args.profile)
    except (OSError, ValueError, ValidationError) as exc:
        print(f"Invalid profile {args.profile}:\n{exc}", file=sys.stderr)
        return 2
    print(f"Profile OK — {_summarize(profile)}")
    if args.validate_only:
        return 0

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if args.run_ai and (not key or key == "test_key"):
        print("--run-ai needs a real ANTHROPIC_API_KEY in the environment.", file=sys.stderr)
        return 2

    return asyncio.run(_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
