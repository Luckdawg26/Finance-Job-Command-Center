# Finance Job Command Center — Account Radar Controls Upgrade

This release makes the command center visibly operational: it timestamps the current screen and the latest source discovery, adds a real SEC Watch setup flow, accepts public ATS board links without token hunting, and provides a one-click import of 20 source-linked Account Radar research leads.

## 1. Replace the current project files

1. Close the existing PowerShell window running the application with `Ctrl+C`.
2. Extract the replacement ZIP **into your existing `finance-job-command-center` folder** and choose **Replace files** if Windows asks. The ZIP deliberately does **not** include `.env`, your local database, your resume, or other private data, so your existing local settings remain in place.
3. Open PowerShell in the project folder and run:

```powershell
.\start-windows.ps1 -Fresh
```

4. Wait until Docker reports that the services have started, then open [http://localhost:8080](http://localhost:8080) in a browser. Use `Ctrl+F5` once to ensure the browser loads the new dashboard files.

## 2. Start using the new Account Radar

On the **Account Radar** section, click **Install 20 researched targets**. This creates missing records only—it will not overwrite your existing accounts or notes. Each record includes a company website, sector, ownership, location, transparent score inputs, a next research action, and one linked public-context source. Contacts are intentionally blank, and each account is clearly marked as a research lead rather than a claim that the company needs advisory services.

The initial **Call this week** item is Stord, based on its October 8, 2026 public credit-facility announcement. Treat it as a source-backed outreach hypothesis that you personally review before taking any action.

## 3. Turn on SEC Watch

1. In Account Radar, click **Configure SEC Watch**. The button now opens a permanent setup panel.
2. In PowerShell—while in this project folder—run:

```powershell
.\configure-sec-watch.ps1
```

3. Enter the business email address that will identify Lucky CFO Advisory to the SEC. The script writes the local `SEC_USER_AGENT` and `SEC_WATCH_ENABLED=true` values and restarts the API, worker, and scheduler.
4. Back in the dashboard, choose **Refresh**, then **Sync SEC Watch**. The catalog includes six current public-company SEC Watch candidates with current ticker/CIK values.

## 4. Add a public job board without finding a token manually

Go to **Sources → Add source** and paste the employer’s public career-board homepage into the new top field. Select **Use link**. The app detects:

- Greenhouse: `https://boards.greenhouse.io/company`
- Lever: `https://jobs.lever.co/company`
- Ashby: `https://jobs.ashbyhq.com/company`

It fills in the proper board identifier for you. The system deliberately does not scrape LinkedIn or Indeed. For broader market coverage, use the optional Adzuna connector only after setting its own API credentials in the local `.env`.

## 5. Know whether data is current

At the top right of the dashboard:

- **Screen refreshed** is the browser’s last successful dashboard data load.
- **Sources checked** is the server’s most recent completed public-source discovery run.

If either is old, use **Refresh** or **Run discovery**. Source Health still shows the exact per-source result, timestamp, and error text.

## Important operating boundary

The command center organizes research, source checks, public signals, call briefs, and application materials. It does **not** send email, place calls, scrape logged-in job sites, or submit applications.
