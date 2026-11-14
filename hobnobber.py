#!/usr/bin/env python3
"""
Hobnobber - Passive Git Metadata & Google Dork Correlation Engine
"""

import argparse
import hashlib
import json
import sys
import urllib.parse
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List

import httpx
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

GITHUB_API = "https://api.github.com"


def fetch_github_profile(client: httpx.Client, username: str) -> Dict[str, Any]:
    resp = client.get(f"{GITHUB_API}/users/{username}")
    if resp.status_code == 404:
        console.print(f"[bold red][!] User '{username}' not found on GitHub.[/bold red]")
        sys.exit(1)
    resp.raise_for_status()
    return resp.json()


def fetch_public_keys(client: httpx.Client, username: str) -> Dict[str, List[str]]:
    ssh_keys: List[str] = []
    gpg_keys: List[str] = []

    ssh_resp = client.get(f"https://github.com/{username}.keys")
    if ssh_resp.status_code == 200 and ssh_resp.text.strip():
        ssh_keys = [line.strip() for line in ssh_resp.text.strip().splitlines() if line.strip()]

    gpg_resp = client.get(f"https://github.com/{username}.gpg")
    if gpg_resp.status_code == 200 and "PGP PUBLIC KEY BLOCK" in gpg_resp.text:
        gpg_keys.append("PGP Public Key Block Present")

    return {"ssh": ssh_keys, "gpg": gpg_keys}


def mine_commit_artifacts(client: httpx.Client, username: str) -> Dict[str, Any]:
    """Extracts author names, commit emails, and active UTC hours from public PushEvents."""
    resp = client.get(f"{GITHUB_API}/users/{username}/events/public?per_page=100")
    if resp.status_code != 200:
        return {"authors": [], "emails": [], "active_hours_utc": {}}

    events = resp.json()
    authors = Counter()
    emails = Counter()
    hours = Counter()

    for event in events:
        created_at = event.get("created_at")
        if created_at:
            dt = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
            hours[f"{dt.hour:02d}:00 UTC"] += 1

        if event.get("type") == "PushEvent":
            commits = event.get("payload", {}).get("commits", [])
            for commit in commits:
                author = commit.get("author", {})
                name = author.get("name")
                email = author.get("email")

                if name:
                    authors[name] += 1
                if email and not email.endswith("users.noreply.github.com"):
                    emails[email] += 1

    return {
        "authors": dict(authors.most_common()),
        "emails": dict(emails.most_common()),
        "active_hours_utc": dict(sorted(hours.items())),
    }


def check_gravatar(client: httpx.Client, email: str) -> str:
    email_hash = hashlib.md5(email.strip().lower().encode("utf-8")).hexdigest()
    url = f"https://www.gravatar.com/avatar/{email_hash}?d=404"
    resp = client.head(url)
    return f"https://gravatar.com/{email_hash}" if resp.status_code == 200 else ""


def generate_google_dorks(username: str, full_name: str, emails: List[str]) -> Dict[str, str]:
    """Builds targeted Google search pivot URLs from discovered Git artifacts."""
    dorks: Dict[str, str] = {}

    def build_url(query: str) -> str:
        return f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}"

    dorks["Cross-Platform Handle"] = build_url(f'"{username}" -site:github.com')

    if full_name:
        dorks["LinkedIn Profile Pivot"] = build_url(f'site:linkedin.com/in/ "{full_name}"')
        dorks["X / Twitter Pivot"] = build_url(f'site:x.com "{full_name}" OR "{username}"')

    for email in emails:
        dorks[f"Email Exposure ({email})"] = build_url(f'intext:"{email}" -site:github.com')
        dorks[f"Paste / Leak Check ({email})"] = build_url(f'site:pastebin.com "{email}"')

    return dorks


def render_report(dossier: Dict[str, Any]) -> None:
    profile = dossier["profile"]
    artifacts = dossier["artifacts"]
    keys = dossier["keys"]
    dorks = dossier["google_dorks"]

    console.print(
        Panel.fit(
            f"[bold green]Target:[/bold green] {profile.get('login')} ({profile.get('name') or 'No Display Name'})\n"
            f"[bold green]Bio:[/bold green] {profile.get('bio') or 'N/A'}\n"
            f"[bold green]Location:[/bold green] {profile.get('location') or 'N/A'} | "
            f"[bold green]Company:[/bold green] {profile.get('company') or 'N/A'}\n"
            f"[bold green]Public Repos:[/bold green] {profile.get('public_repos')} | "
            f"[bold green]SSH Keys:[/bold green] {len(keys['ssh'])} | "
            f"[bold green]GPG Keys:[/bold green] {len(keys['gpg'])}",
            title="[bold cyan]Hobnobber // OSINT Dossier[/bold cyan]",
            border_style="green",
        )
    )

    art_table = Table(title="Harvested Git Commit Artifacts", border_style="green")
    art_table.add_column("Type", style="cyan")
    art_table.add_column("Artifact", style="bold white")
    art_table.add_column("Occurrences", style="yellow")
    art_table.add_column("Gravatar", style="magenta")

    for author, count in artifacts["authors"].items():
        art_table.add_row("Author Name", author, str(count), "-")

    for email, count in artifacts["emails"].items():
        grav = dossier["gravatars"].get(email) or "Not Found"
        art_table.add_row("Commit Email", email, str(count), grav)

    if not artifacts["authors"] and not artifacts["emails"]:
        art_table.add_row("-", "No recent public PushEvents found", "-", "-")

    console.print(art_table)

    dork_table = Table(title="Automated Google Dork Pivots", border_style="green")
    dork_table.add_column("Pivot Vector", style="cyan")
    dork_table.add_column("Search URL", style="green")

    for label, url in dorks.items():
        dork_table.add_row(label, url)

    console.print(dork_table)


def main() -> None:
    parser = argparse.ArgumentParser(description="Hobnobber - Git & Google OSINT Correlation Tool")
    parser.add_argument("username", help="Target GitHub username")
    parser.add_argument("-o", "--output", help="Export full dossier to JSON file", default=None)
    parser.add_argument("--token", help="Optional GitHub Personal Access Token for higher rate limits", default=None)
    args = parser.parse_args()

    headers = {"Accept": "application/vnd.github.v3+json", "User-Agent": "Hobnobber-OSINT/1.0"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"

    with httpx.Client(headers=headers, timeout=15.0) as client:
        console.print(f"[cyan][*] Hobnobbing GitHub artifacts for [bold]{args.username}[/bold]...[/cyan]")
        profile = fetch_github_profile(client, args.username)
        keys = fetch_public_keys(client, args.username)
        artifacts = mine_commit_artifacts(client, args.username)

        if profile.get("email") and profile["email"] not in artifacts["emails"]:
            artifacts["emails"][profile["email"]] = 1

        gravatars = {email: check_gravatar(client, email) for email in artifacts["emails"]}
        dorks = generate_google_dorks(
            username=args.username,
            full_name=profile.get("name") or "",
            emails=list(artifacts["emails"].keys()),
        )

    dossier = {
        "target": args.username,
        "profile": {
            "login": profile.get("login"),
            "name": profile.get("name"),
            "bio": profile.get("bio"),
            "company": profile.get("company"),
            "location": profile.get("location"),
            "blog": profile.get("blog"),
            "public_repos": profile.get("public_repos"),
            "created_at": profile.get("created_at"),
        },
        "keys": keys,
        "artifacts": artifacts,
        "gravatars": gravatars,
        "google_dorks": dorks,
    }

    render_report(dossier)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(dossier, f, indent=2)
        console.print(f"\n[bold green][+] JSON dossier saved to {args.output}[/bold green]")


if __name__ == "__main__":
    main()
