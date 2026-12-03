# Gmail Label-Only Intake — Setup Basis

The Finance Job Command Center’s Gmail intake is optional. It uses IMAP only after the user enables it locally with `connect-gmail-alerts.ps1`. The script stores the Gmail address, app password, and a dedicated label name in the user’s local `.env` file. These values are not committed to source control or stored in the application database.

Google describes an app password as a 16-digit passcode and requires 2-Step Verification before one can be created. Google also notes that app passwords can be unavailable for work/school-managed accounts, Advanced Protection accounts, or accounts using security-key-only 2-Step Verification. The connector is therefore intentionally optional and reports a local configuration error rather than attempting to access a mailbox without the designated credentials.

For personal Gmail accounts, Google states that IMAP access is on by default as of January 2025. The application reads only the user-selected mailbox label, defaulting to `JobAlerts`, in read-only mode. It does not send email, modify messages, or access other labels. The user should create a Gmail filter that applies this label solely to selected job-alert emails.

**References**

[1]: https://support.google.com/mail/answer/185833?hl=en "Sign in with app passwords"
[2]: https://support.google.com/mail/answer/7126229?hl=en "Add Gmail to another email client"
