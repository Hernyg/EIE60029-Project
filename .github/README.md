# Workflows

D's build/test workflow is prepared in `workflows/d-shared.yml`. It runs PostgreSQL, migration/API/browser checks, contract export verification and a container-start check. Local checks are documented in `Project/d-shared/README.md`; a GitHub Actions pass is not claimed until the workflow runs remotely. Publishing requires workflow write permission. Deployment remains separate work.
