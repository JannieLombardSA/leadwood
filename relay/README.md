# Feedback relay

Lets people send a problem report or a feature suggestion from GPU
Dashboard **without a GitHub account**. The app posts the text to this
small Google Apps Script web app, which creates the GitHub issue with
the project owner's key. The key is kept in the script's settings, not
in the app, so it can't be copied out of the public source code.

Until the relay is set up, the app opens a filled-in GitHub issue in
the browser instead (which needs a GitHub account).

## Setting it up (about 10 minutes, once)

1. **Make a GitHub key that can only create issues.**
   GitHub → Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token.
   - Repository access: *Only select repositories* → `gpu-dashboard`.
   - Permissions → Repository permissions → **Issues: Read and write**.
     Leave everything else on *No access*.
   - Choose an expiry date and note it in your diary: the relay stops
     working when the key expires, until you paste in a new one.
   - Copy the key (it is shown once).
2. **Create the script.** Go to <https://script.google.com> → New
   project. Name it "GPU Dashboard feedback relay". Delete what is in
   `Code.gs` and paste in all of `feedback-relay.gs`. Save.
3. **Store the key in the script, not in the code.** Project Settings
   (gear icon) → Script properties → Add script property:
   - `GITHUB_TOKEN` = the key from step 1
   - `GITHUB_REPO` = `JannieLombardSA/gpu-dashboard`
4. **Publish it.** Deploy → New deployment → type *Web app*.
   - Execute as: **Me**
   - Who has access: **Anyone**
   - Deploy, allow the permissions Google asks for (it needs to fetch
     web addresses and use its cache), and copy the **Web app URL**
     (it ends in `/exec`).
5. **Check it.** Open the URL in a browser: it should show
   `{"ok":true,"service":"gpu-dashboard-feedback"}`.
6. **Put the URL in the app** (done for the official relay) in
   `gpu_dashboard/resources/feedback/feedback.json` (`relay_url`) and
   release a new version.

## Limits and safety

- Text only: the title (up to 120 characters), the text (up to 60,000)
  and the app version. Anything else is refused.
- At most 30 issues an hour in total, so a flood of junk can't bury
  the issue list; after that the app says to try again later.
- Problem reports are labelled `bug`, suggestions `enhancement`, and
  every issue says it was sent without a GitHub account.
- Everyone who sends knows it becomes a **public** GitHub issue; the
  app says so above the Send button.
- If junk does get through, close the issues and, if needed, change
  "Who has access" or delete the deployment; the app then shows a
  "could not be sent" message and people can still use Copy.
- Executions (left menu in Apps Script) shows each request and any
  error GitHub gave, for checking problems.
- To change the script later: Deploy → Manage deployments → edit →
  Version: *New version*. This keeps the same URL, so the app doesn't
  need updating.
