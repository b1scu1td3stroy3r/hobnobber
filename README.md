# Hobnobber

> [!NOTE]
> **The commit email and author lookup doesn't currently return anything.** GitHub removed commit details from its public events feed in October 2025, and Hobnobber relied on them. The public key check, activity hours and search links don't use that data.

**Passive Git Metadata & Google Dork Correlation Engine**

Hobnobber automates the pivot loop between public Git commit history and open-web search reconnaissance. It extracts unmasked commit emails, author identities, public SSH/GPG key indicators, and UTC activity windows from GitHub, cross-references Gravatar hashes, and generates targeted Google Dork pivots.

## Features
* **Commit Event Mining:** Parses public PushEvent payloads to uncover author names and non-masked email addresses.
* **Key & Gravatar Enumeration:** Checks public .keys / .gpg endpoints and resolves MD5 email hashes against Gravatar profiles.
* **Activity Window Tracking:** Logs UTC activity hours to assist with timezone correlation.
* **Google Dork Pivot Generation:** Builds targeted search queries for LinkedIn, X, pastebins, and cross-platform handle reuse without requiring paid SERP APIs.
* **Structured Exports:** Outputs clean terminal tables via rich and machine-readable JSON dossiers (-o).

## Quickstart

    git clone https://github.com/b1scu1td3stroy3r/hobnobber.git
    cd hobnobber
    pip install -r requirements.txt

### Usage

    # Basic scan
    python hobnobber.py <target_username>

    # Export structured JSON report
    python hobnobber.py <target_username> -o report.json

    # Authenticated scan (5,000 req/hr limit)
    python hobnobber.py <target_username> --token YOUR_GITHUB_PAT

## Disclaimer
This tool relies exclusively on publicly accessible endpoints and passive search query generation. Intended strictly for authorized OSINT research, defensive exposure auditing, and educational use.
