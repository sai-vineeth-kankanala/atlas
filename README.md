# Atlas

A personal assistant that reads your email and tells you what matters: bills, deadlines, interviews and
where each job application stands. You can ask it questions by typing or by talking.

It runs on your own computer with free, local AI. It is read-only: it cannot send email, pay bills or
change anything in your Gmail account.

![Atlas dashboard with upcoming deadlines, bills, a job pipeline and the voice assistant](docs/dashboard.png)

*The dashboard, showing the made-up sample emails included in this repository.*

**Built with** Python, FastAPI, SQLAlchemy, PostgreSQL, Angular, Ollama and faster-whisper.

## What it does

- **Reads email**: copies recent Gmail messages into a local database, or loads synthetic samples to try it out.
- **Extracts facts**: category, amount, due date, interview time and company, using a local model through Ollama.
- **Checks the AI**: amounts and dates must be backed by a quote found in the email. Each result is marked
  `verified`, `check` or `review`, and the dashboard highlights the proof.
- **Tracks job applications**: one entry per company, from applied to offer or rejection.
- **Answers questions**: an agent looks things up with read-only tools and shows each step live.
- **Talks**: hands-free conversation with follow-up questions; you can interrupt it.

## How it works

```text
Gmail (read-only) or samples
        |  sync / load-samples
        v
   PostgreSQL  <-->  analyze: local AI extracts facts, then plain code checks them
        |
        v
     FastAPI   <-->  assistant: local AI with read-only tools, plus speech to text
        |
        v
 Angular dashboard
```

On the 17 sample emails, `qwen2.5:7b` gets every category, amount and date right. The samples are small and
made up, so expect lower accuracy on real mail. Run `python -m atlas.cli eval` to measure it yourself.

## Setup

You need Python 3.11+, Node.js, Docker and [Ollama](https://ollama.com). Commands are for Windows PowerShell.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then set TOKEN_ENCRYPTION_KEY; the file explains how
docker compose up -d            # PostgreSQL
ollama pull qwen2.5:7b          # or another model with tool support; set OLLAMA_MODEL to match
cd web; npm install; cd ..
```

### Load some email

To try it with made-up emails:

```powershell
python -m atlas.cli load-samples
python -m atlas.cli analyze
```

To use your own email, follow the next section instead.

### Connect your Gmail

Atlas uses your own Google Cloud project, so nobody else is involved. You do this once, and it is free.

1. Open the [Google Cloud Console](https://console.cloud.google.com), sign in and create a project, for
   example "Atlas".
2. Search for **Gmail API** and click **Enable**.
3. Open **Google Auth Platform** (called **OAuth consent screen** in older versions) and click **Get started**.
   Enter an app name and your email address, and choose **External** as the audience.
4. Under **Audience**, add your own Gmail address as a **test user**. Without this, Google blocks the sign-in.
5. Under **Clients**, create an OAuth client of type **Desktop app** and download its JSON file.
6. Rename the file to `credentials.json` and put it in this folder. Git ignores it; never share or commit it.
7. Check that `TOKEN_ENCRYPTION_KEY` is set in `.env`. It encrypts your sign-in on disk.
8. Copy your email and let the AI read it:

   ```powershell
   python -m atlas.cli sync --days 30
   python -m atlas.cli analyze --limit 200
   ```

The first `sync` opens your browser. Google warns that it hasn't verified the app, which is expected because
the app is your own: check that it shows the name you chose, then continue. Atlas asks only for permission to
**read** Gmail.

Analysis can take several seconds per email. Run both commands again whenever you want new mail; emails
already stored are skipped. Samples and real email share one database.

| Problem | Fix |
| --- | --- |
| `credentials.json not found` | Check the file name and that it is in this folder. Windows may have saved it as `credentials.json.json`. |
| `Access blocked` or `access_denied` | Add your Gmail address as a test user (step 4). |
| `Gmail API has not been used` | Enable the Gmail API in the same project (step 2). |
| `invalid_grant` or expired token | Google ends sign-ins after 7 days while the app is in testing. Delete `data/google_token.bin` and run `sync` again. |

To disconnect, remove Atlas from your [Google account connections](https://myaccount.google.com/connections)
and delete `data/google_token.bin`.

### Run it

In two terminals:

```powershell
uvicorn atlas.api:app --reload          # with .venv activated
```

```powershell
cd web; npm start
```

Open http://localhost:4200. The first voice question downloads the speech model (about 150 MB).

## Command line

| `python -m atlas.cli ...` | What it does |
| --- | --- |
| `sync --days 30` | Copy recent Gmail into the database |
| `load-samples` | Load synthetic emails |
| `analyze --limit 20` | Run the AI on new emails and update the job tracker |
| `stats`, `insights`, `jobs` | Show stored emails, findings and applications |
| `upcoming --days 14`, `reminders --days 7` | Show what is coming up |
| `ask "What's due this week?"` | Ask a question |
| `eval` | Measure AI accuracy on the samples |
| `reverify` | Re-run the checks on stored results without the AI |

## Privacy and security

- Gmail access uses the `gmail.readonly` permission. The sign-in token is encrypted on disk.
- Email bodies are stored unencrypted in your local PostgreSQL database. They are never logged.
- With the default `AI_PROVIDER=ollama`, email text stays on your computer. Setting it to `claude` sends
  email text to Anthropic's paid API for analysis.
- Voice recordings are transcribed in memory and discarded. Answers are read by an installed offline voice.
- The API has no login. It accepts only requests addressed to this computer, so don't expose it to a network.
- Email is treated as untrusted: suspicious messages never appear in reminders or bills.

## Tests

```powershell
python -m pytest
cd web; npm test -- --watch=false
```

The tests use fakes, so they need neither Ollama, Docker nor Gmail.

## License

[MIT](LICENSE)
