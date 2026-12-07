# Security Policy

## Reporting a Vulnerability

To report a security vulnerability, please open a GitHub issue with the label `security`.

## Data Handling

- All patient records in this project are **generated test data** — created by the Synthea engine and containing no real PHI
- No real patient data is stored, transmitted, or processed at any point
- `.env` files containing API credentials are excluded from version control via `.gitignore`
- AWS credentials follow least-privilege IAM principles

## Secrets Management

- API keys and credentials are managed via environment variables only
- See `.env.example` for required variables — never commit a populated `.env` file
- Snowflake credentials use role-based access control (RBAC)
