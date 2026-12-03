# Upgrade to the Opportunity Intake Release

This release fixes the source errors, adds a one-click verified starter catalog, shows why items are screened out, creates the **Pay to verify** lane for high-fit roles with unknown compensation, and adds an optional Gmail job-alert label intake.

## Upgrade in three steps

1. Download `finance-job-command-center-opportunity-upgrade.zip` into your **Downloads** folder. Do **not** delete your existing `finance-job-command-center` folder or its `.env` file.

2. Open PowerShell and run these commands exactly:

```powershell
cd "$HOME\Downloads\finance-job-command-center"
docker compose down
Expand-Archive -LiteralPath "$HOME\Downloads\finance-job-command-center-opportunity-upgrade.zip" -DestinationPath . -Force
.\start-windows.ps1
```

The last command rebuilds the local images and starts the app. Leave that PowerShell window open while using the app.

3. Open [http://localhost:8080](http://localhost:8080). In the dashboard, click **Install starter catalog**, then **Run discovery**.

## What changes on first start

- The app automatically pauses prior starter sources that repeatedly returned public API `404` responses.
- The catalog installs only the currently verified public boards. You do not need to enter board tokens or Lever slugs to begin.
- The dashboard now reports a completed run, fetched count, exclusions, source error text, and last sync time.
- Only fresh (72 hours or less), US-eligible positions with verified pay are eligible for the response workflow. High-fit positions with unclear pay are held in **Pay to verify** and cannot generate a packet or be marked applied.
- The dashboard now binds only to this computer at `127.0.0.1:8080`.

## Optional Gmail job alerts

After the upgrade is working, click **Gmail alerts** in the dashboard. It will show the exact local setup steps. The feature reads only the Gmail label you choose (default: `JobAlerts`), stores no full email body, never sends email, and never submits an application.
