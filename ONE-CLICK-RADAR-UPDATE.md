# One-Click Account Radar Update

The prior upgrade instructions assumed the new files had already been copied into the folder Docker builds from. If the older dashboard is still visible, the release was likely extracted beside—or inside—a different folder, while Docker continued to build the old project files.

## Do this exactly once

1. Download the `finance-job-command-center-radar-controls-one-click-update.zip` file.
2. In **Downloads**, right-click the ZIP and choose **Extract All**. Leave Windows’ suggested extraction folder selected.
3. Open that extracted folder and double-click:

   ```text
   RUN-RADAR-CONTROLS-UPDATE.bat
   ```

4. If Windows asks whether to allow the script, choose **Run anyway** only if the folder came from this supplied update. The script will:
   - copy the upgraded files into `C:\Users\mluck\Downloads\finance-job-command-center`;
   - preserve `.env`, `data\local`, local databases, your resume, and any private settings;
   - prove the Account Radar release marker is in the target folder;
   - stop the old containers; and
   - force a no-cache Docker rebuild and recreate the services.
5. Leave the PowerShell window open until the build completes and services start. Open [http://localhost:8080](http://localhost:8080), then press `Ctrl+F5` once.

## What you should see after the update

At the top: **Screen refreshed** and **Sources checked** timestamps.

In Account Radar: an **Install 20 researched targets** button, an **Add account** button, and a **Configure SEC Watch** button that opens an instructions panel. After you click **Install 20 researched targets**, the page will show 20 accounts, one current **Call this week** research hypothesis, and 20 source-linked public-context records.

## If it stops with an error

Do not delete the project folder or Docker volume. Take a screenshot of the final PowerShell output and send it here. The updater exits before rebuilding if it cannot verify the expected new source files.
