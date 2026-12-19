# Code signing policy

**Status:** the installers are **not signed** yet. Every release can be checked another way: compare its
`SHA256SUMS.txt` and verify its GitHub build attestation (see [Verify a download](#verify-a-download)). Hibr plans
to apply for free code signing for open-source projects from the [SignPath Foundation](https://signpath.org) once
the project is more widely used; the release workflow is ready for it, and this page will say when it starts.

## What gets signed

- The Windows installers attached to each [GitHub release](https://github.com/Alaa-Eldeen-Essam/hibr/releases):
  `Hibr_<version>_x64-setup.exe` and `Hibr_<version>_x64_en-US.msi`.
- Only files built from this repository's source code by its public GitHub Actions workflow
  ([`.github/workflows/release.yml`](https://github.com/Alaa-Eldeen-Essam/hibr/blob/main/.github/workflows/release.yml)).
  Nothing built on a personal computer is ever signed.
- Hibr contains no proprietary code. Third-party components keep their own open-source licences (see `NOTICE`).

The macOS and Linux files are not code-signed. Every file on a release, on every system, can be checked with the
`SHA256SUMS.txt` attached to the release and with GitHub's build attestations (see *Verify a download* below).

## Team and roles

| Role | Who |
|---|---|
| Author, committer and reviewer | [Alaa Eldeen Essam](https://github.com/Alaa-Eldeen-Essam) |
| Approver (approves each signing request in SignPath) | [Alaa Eldeen Essam](https://github.com/Alaa-Eldeen-Essam) |

Everyone with these roles uses multi-factor authentication on GitHub and SignPath. Each release is signed only after
a person approves its signing request.

## Verify a download

```bash
# 1. the checksum must match the line for your file in SHA256SUMS.txt on the release page
sha256sum Hibr_<version>_x64-setup.exe          # Windows PowerShell: Get-FileHash <file>

# 2. GitHub confirms the file was built by this repository's workflow, from a specific commit
gh attestation verify Hibr_<version>_x64-setup.exe -R Alaa-Eldeen-Essam/hibr
```

## Privacy

Hibr runs on your computer. It sends nothing anywhere unless you ask it to:

- `hibr pull` downloads the model files you choose, after showing you the list of files and their sources.
- A cloud engine (Gemini, Mistral, Claude, OpenAI, OpenRouter) uploads the pages you read with it to that company,
  only after you pick it, using your own API key. The app asks before the first page leaves your computer.
- The `server` engine sends pages only to the address you set for your own model server.
- Once a day, Hibr asks GitHub's public release list whether a newer version is out, to show an update notice. No
  data about you or your documents is sent. Switch it off in Settings or with `HIBR_NO_UPDATE_CHECK=1`.

Hibr has no telemetry, no analytics and no accounts.
