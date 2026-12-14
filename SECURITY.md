# Security Policy

## Reporting a vulnerability

Do not publish credentials, API tokens, signing keys, personal data, or exploitable vulnerability details in public issues.

For this development repository, report suspected vulnerabilities privately to the repository owner through GitHub. Include the affected path, impact, and safe reproduction steps. Do not include live secrets in the report.

## Secrets and local configuration

- Keep credentials in environment variables or GitHub Actions Secrets.
- Never commit production API keys, passwords, private signing keys, keystores, or database credentials.
- Treat any credential committed to Git history as exposed: revoke or rotate it, then remove it from the repository history where appropriate.
- Keep Android release-signing material outside the repository and back it up securely.
- Review workflow logs and artifacts before making the repository public; logs and artifacts may disclose build paths or configuration.

## Supported project scope

This policy applies to the WISE CITY RP source repository and its build workflows. It does not imply that the game client can keep embedded assets or client-side secrets confidential after distribution.
