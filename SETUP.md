# Automatic Profile Data Tracking Setup

This repository automatically fetches GitHub contribution and repository data daily and regenerates the SVG cards in `cards/`.

## How it works

1. `.github/workflows/profile-cards.yml` runs every day at `00:17 UTC` (and whenever you trigger it manually via **Actions → Refresh GitHub profile cards → Run workflow** or push changes to the script/workflow).
2. `scripts/render_profile_cards.py` queries the GitHub GraphQL API for:
   - The rolling 12-month contribution calendar (including `contributionLevel`).
   - Public profile counts (followers, public repos, total stars, total forks).
   - Top languages and live metadata (description, language, stars, forks) for featured repos.
3. It saves the snapshot to `data/contributions.json` and re-renders all SVGs in `cards/`.
4. GitHub Actions commits and pushes the updated files only when data actually changed.

## One-time GitHub repository setup

1. Go to **Settings → Actions → General → Workflow permissions**.
2. Select **Read and write permissions** and click **Save**.
3. Push these files to `main`. The workflow will run automatically on push and daily after that.
4. *(Optional)* To include **private** contributions in your stats:
   - Create a fine-grained or classic Personal Access Token with `read:user` scope.
   - Add it under **Settings → Secrets and variables → Actions** as `GH_PAT`.
   - Without `GH_PAT`, the workflow automatically falls back to `secrets.GITHUB_TOKEN` (tracks public contributions and repos).

## Local preview

```bash
python scripts/render_profile_cards.py             # uses cached data/contributions.json if no token
STATIC=1 python scripts/render_profile_cards.py    # disables CSS enter animation
GITHUB_TOKEN=YOUR_TOKEN python scripts/render_profile_cards.py
```

Optional environment variables:
- `GITHUB_USERNAME` (default: `SOUMYADEEPDEY1217`)
- `PORTRAIT_URL` (HTTPS image URL to display inside `cards/hero.svg`)
- `SKIP_FONT=1` (skip downloading/subsetting `Fira Code`)
