# Opportunity Radar Upgrade — Windows steps

This update adds the **Account Radar**, source-cited **SEC Watch**, direct public **Ashby** boards, optional **Adzuna** search, and review-controlled call briefs. It also includes the prior metric drill-down improvement.

## Upgrade the existing local app

1. Download the replacement ZIP to `C:\Users\mluck\Downloads`.
2. Open PowerShell in your existing project folder:

   ```powershell
   cd $HOME\Downloads\finance-job-command-center
   ```

3. Stop the current local containers:

   ```powershell
   docker compose down
   ```

4. Extract the ZIP **over the existing `finance-job-command-center` folder** and choose **Replace files** if Windows asks. The ZIP intentionally excludes your `.env`, local profile, and database volume.

5. In the project folder, force a clean rebuild and start the update:

   ```powershell
   .\start-windows.ps1 -Fresh
   ```

   Leave this PowerShell window open while Docker is running. The first clean rebuild can take a few minutes. Wait until you see the service logs and no more build errors.

6. Open [http://localhost:8080](http://localhost:8080) in a new browser tab, then hard-refresh with `Ctrl+F5`. You know this upgrade is live when you see **Account Radar** in the left navigation and **Business Development** above the job pipeline.

## First useful actions

- Click **Install starter catalog** and then **Run discovery**.
- In **Account Radar**, click **Add account** for a target company. Put only the companies you want to research into the call workflow.
- For a public company, enter its ticker or CIK. To activate SEC Watch, add these lines to your local `.env`, then run `.\start-windows.ps1` again:

  ```dotenv
  SEC_USER_AGENT=Your Name your-email@example.com
  SEC_WATCH_ENABLED=true
  ```

- Open any account and select **Build call brief**. The brief is a draft only; the app does not place calls, send messages, or send email.

## Optional broader coverage

- Add an **Ashby public board** in Source health when you know a target employer’s public Ashby board name.
- Add an **Adzuna search** only after placing `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` in `.env`. Its broad-market results are treated as leads until you verify the employer posting.

See `README.md` in the project folder for the detailed operating guide and safeguards.
