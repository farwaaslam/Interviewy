# Interviewy

AI-powered mock interview web application for students, graduates and job seekers.

**Live website:** ADD-YOUR-LIVE-LINK-HERE

Click **Try Demo** on the first page to use it without creating an account.

## What it does
1. The user chooses a major, degree level and difficulty.
2. Gemini AI writes 10 technical interview questions with model answers.
3. The user answers by typing or speaking, with a 10-minute timer.
4. AI scores every answer from 0 to 1 and gives feedback.
5. The report shows the score, strengths, areas to improve and study resources, and downloads as a PDF.

**User modules:** registration and login, dashboard, profile, mock interview with history and reports, study resources, feedback.

**Admin modules:** analytics dashboard, user management, interview management, content management, feedback approval, system logs.

## Tech stack
| Part | Technology |
|---|---|
| AI model | Google Gemini (`gemini-3.5-flash-lite`) |
| Backend | Python, Flask, Gunicorn |
| Database | MySQL 8 with views, triggers, stored procedures and a function |
| Frontend | HTML, CSS, JavaScript, Tailwind CSS |
| PDF and email | ReportLab, Gmail SMTP |
| Hosting | Railway |

## How the AI works
The backend sends Gemini a prompt with the major, degree and difficulty and asks for JSON. Each answer is sent back with the question and model answer for scoring. If Gemini is unavailable during scoring, a simple word-matching score is used and marked as an estimate.

## Run it locally (Windows)
You need Python 3.9 or newer, MySQL 8 and a Gemini API key from [Google AI Studio](https://aistudio.google.com).

```
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
```

Open `.env` and fill in your Gemini key and MySQL password. Then run:

```
python create_admin.py
python app.py
```

Open http://127.0.0.1:5000. The database and its tables are created automatically.

## Environment variables
| Name | Purpose |
|---|---|
| `GEMINI_API_KEY` | Gemini API key |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` | MySQL connection |
| `SECRET_KEY` | Protects login sessions (live website) |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Creates the first admin (live website) |
| `GMAIL_SENDER`, `GMAIL_PASSWORD` | Optional, for emailing reports |

## Known limits
- The free Gemini plan allows a limited number of requests per minute. The page shows a countdown when the limit is reached.
- Emailing reports works locally. It is hidden on the live website because the hosting plan blocks SMTP, so the PDF download is used instead.
- Voice input depends on the browser. Chrome is recommended.
