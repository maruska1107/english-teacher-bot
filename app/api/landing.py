from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

STYLE = """
:root { color-scheme: light; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
  background: #f7f8fb;
  color: #111827;
  line-height: 1.6;
}
.page { max-width: 820px; margin: 0 auto; padding: 48px 20px; }
.card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 20px;
  padding: 32px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.08);
}
h1 { margin: 0 0 12px; font-size: 34px; line-height: 1.15; }
h2 { margin-top: 30px; font-size: 20px; }
p, li { font-size: 16px; }
.lead { color: #374151; font-size: 18px; }
.button {
  display: inline-block;
  margin: 18px 0 8px;
  padding: 13px 18px;
  border-radius: 12px;
  background: #2563eb;
  color: #ffffff;
  text-decoration: none;
  font-weight: 700;
}
.note {
  margin-top: 24px;
  padding: 16px;
  border-radius: 14px;
  background: #eff6ff;
  color: #1e3a8a;
}
code { padding: 2px 6px; border-radius: 6px; background: #f3f4f6; }
a { color: #2563eb; }
"""


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="zoom-domain-verification" content="ZOOM_verify_c5df37580d2446f59658896a833eec7a">
  <title>{title}</title>
  <style>{STYLE}</style>
</head>
<body>
  <main class="page">
    <section class="card">
      {body}
    </section>
  </main>
</body>
</html>"""


def _head_response() -> str:
    return ""


@router.head("/", response_class=HTMLResponse)
def root_landing_page_head() -> str:
    return _head_response()


@router.get("/", response_class=HTMLResponse)
def root_landing_page() -> str:
    return zoom_landing_page()


@router.head("/zoom", response_class=HTMLResponse)
def zoom_landing_page_head() -> str:
    return _head_response()


@router.get("/zoom", response_class=HTMLResponse)
def zoom_landing_page() -> str:
    return _page(
        "English Tutor AI — Zoom connection",
        """
      <h1>English Tutor AI</h1>
      <p class="lead">
        English Tutor AI helps English tutors generate practical lesson reports from their Zoom lessons.
      </p>

      <h2>How to connect Zoom</h2>
      <ol>
        <li>Open the Telegram bot.</li>
        <li>Send <code>/connect_zoom</code>.</li>
        <li>Authorize Zoom.</li>
        <li>Add the Zoom meeting on the student or group page in the Telegram teacher cabinet.</li>
      </ol>

      <a class="button" href="https://t.me/EnglishTutorHelperAIBot" rel="noopener noreferrer">
        Open Telegram Bot
      </a>

      <h2>Data handling</h2>
      <ul>
        <li>The app only processes meetings explicitly added by the tutor.</li>
        <li>The app does not store video recordings.</li>
        <li>Source lesson data is deleted after processing; only the generated report is stored.</li>
      </ul>

      <div class="note">
        To connect your Zoom account, start from Telegram. This lets the app link the Zoom authorization
        to the correct tutor.
      </div>
        """,
    )


@router.head("/privacy", response_class=HTMLResponse)
def privacy_policy_head() -> str:
    return _head_response()


@router.get("/privacy", response_class=HTMLResponse)
def privacy_policy() -> str:
    return _page(
        "English Tutor AI — Privacy Policy",
        """
      <h1>Privacy Policy</h1>
      <p class="lead">Last updated: July 27, 2026</p>
      <p>
        English Tutor AI helps English tutors analyze their own Zoom lessons and prepare lesson reports.
        This Privacy Policy explains what information the app collects, uses, shares, retains, and deletes.
      </p>

      <h2>Information we collect</h2>
      <ul>
        <li>Telegram user ID for access control and report delivery.</li>
        <li>Zoom OAuth authorization data needed to access the connected tutor's Zoom lesson data.</li>
        <li>Zoom meeting identifiers for meetings explicitly added by the tutor.</li>
        <li>Lesson source data made available by Zoom, such as cloud recording transcript data.</li>
        <li>Generated lesson reports and structured analysis results.</li>
      </ul>

      <h2>How we use information</h2>
      <ul>
        <li>To connect a tutor's Zoom account after the tutor authorizes the app.</li>
        <li>To process only the Zoom meetings that the tutor explicitly adds in Telegram.</li>
        <li>To generate and send lesson reports to the tutor.</li>
        <li>To operate, secure, debug, and improve the service.</li>
      </ul>

      <h2>Data retention</h2>
      <p>
        The app does not store video recordings. Source lesson data is deleted after processing.
        The app stores the generated report, structured analysis result, meeting identifiers,
        and service records needed to operate the app.
      </p>

      <h2>Sharing</h2>
      <p>
        We do not sell personal information. Data may be processed by infrastructure and service providers
        needed to run the app, including Telegram, Zoom, hosting providers, and the configured AI provider.
      </p>

      <h2>Your data subject rights</h2>
      <p>
        Depending on your location, you may have data subject rights, including the right to request access,
        correction, deletion, restriction, portability, or objection to processing of your personal information.
        To exercise these rights, contact support through the Telegram bot:
        <a href="https://t.me/EnglishTutorHelperAIBot">https://t.me/EnglishTutorHelperAIBot</a>.
      </p>

      <h2>Removing access</h2>
      <p>
        A tutor can disconnect Zoom by sending <code>/disconnect_zoom</code> to the Telegram bot.
        You can also remove the app from your Zoom account in Zoom Marketplace settings.
      </p>
        """,
    )


@router.head("/terms", response_class=HTMLResponse)
def terms_of_use_head() -> str:
    return _head_response()


@router.get("/terms", response_class=HTMLResponse)
def terms_of_use() -> str:
    return _page(
        "English Tutor AI — Terms of Use",
        """
      <h1>Terms of Use</h1>
      <p class="lead">Last updated: July 27, 2026</p>
      <p>
        These Terms of Use govern access to English Tutor AI, a Telegram-based assistant that connects
        to Zoom with tutor authorization and generates practical English lesson reports.
      </p>

      <h2>Use of the service</h2>
      <ul>
        <li>You must only connect Zoom accounts and meetings that you are authorized to use.</li>
        <li>You are responsible for notifying students and participants when lesson data is analyzed.</li>
        <li>You must comply with Zoom, Telegram, and applicable laws when using the service.</li>
      </ul>

      <h2>Reports</h2>
      <p>
        Reports are generated to assist tutors and may contain automated analysis. You should review reports
        before sending them to students or relying on them for educational decisions.
      </p>

      <h2>Availability</h2>
      <p>
        The service is provided for tutor workflow support. We may update, pause, or change functionality
        as needed for security, maintenance, or product improvements.
      </p>

      <h2>Support</h2>
      <p>
        For help, open the Telegram bot:
        <a href="https://t.me/EnglishTutorHelperAIBot">https://t.me/EnglishTutorHelperAIBot</a>.
      </p>
        """,
    )


@router.head("/support", response_class=HTMLResponse)
def support_head() -> str:
    return _head_response()


@router.get("/support", response_class=HTMLResponse)
def support() -> str:
    return _page(
        "English Tutor AI — Support",
        """
      <h1>Support</h1>
      <p class="lead">Need help with English Tutor AI?</p>
      <p>
        English Tutor AI provides support for app setup, Zoom connection issues, meeting processing,
        vocabulary cards, and student flashcard practice.
      </p>

      <h2>Support channels</h2>
      <ul>
        <li>
          Email support:
          <a href="mailto:support@englishtutorai.ru">support@englishtutorai.ru</a>
        </li>
        <li>
          Telegram support:
          <a href="https://t.me/EnglishTutorHelperAIBot">https://t.me/EnglishTutorHelperAIBot</a>
        </li>
      </ul>
      <a class="button" href="https://t.me/EnglishTutorHelperAIBot" rel="noopener noreferrer">
        Open EnglishTutorHelperAIBot in Telegram
      </a>

      <h2>What to include</h2>
      <p>Please include enough information for the support team to investigate the issue:</p>
      <ul>
        <li>Your Zoom connection status or the command you used.</li>
        <li>The Zoom meeting link or meeting ID related to the issue, if applicable.</li>
        <li>A short description of what happened and what you expected.</li>
        <li>Any error message shown in Telegram or the WebApp.</li>
      </ul>

      <h2>First response SLA</h2>
      <p>
        We aim to send a first response within 2 business days. Urgent access or Zoom connection issues
        are prioritized when enough details are provided.
      </p>

      <h2>Useful commands</h2>
      <ul>
        <li><code>/start</code> — show onboarding information.</li>
        <li><code>/connect_zoom</code> — connect your Zoom account.</li>
        <li><code>/disconnect_zoom</code> — remove the Zoom connection.</li>
        <li><code>/status</code> — check connection status.</li>
        <li>In the teacher cabinet, open a student or group to add a Zoom meeting for analysis.</li>
      </ul>
        """,
    )


@router.head("/documentation", response_class=HTMLResponse)
def documentation_head() -> str:
    return _head_response()


@router.get("/documentation", response_class=HTMLResponse)
def documentation() -> str:
    return _page(
        "English Tutor AI — Zoom App Documentation",
        """
      <h1>Zoom App Documentation</h1>
      <p class="lead">
        This guide explains how to add, use, troubleshoot, and remove the English Tutor AI Zoom integration.
      </p>

      <h2>Adding English Tutor AI</h2>
      <ol>
        <li>Open the Telegram bot: <a href="https://t.me/EnglishTutorHelperAIBot">EnglishTutorHelperAIBot</a>.</li>
        <li>Send <code>/connect_zoom</code>.</li>
        <li>Open the generated Zoom authorization link.</li>
        <li>Sign in to the Zoom account that owns or has access to the lessons you want to process.</li>
        <li>Approve the requested Zoom permissions.</li>
        <li>Return to Telegram. The bot will confirm that Zoom is connected.</li>
      </ol>

      <h2>Requirements before using Zoom features</h2>
      <ul>
        <li>The tutor must connect a Zoom account with access to the meeting data.</li>
        <li>The lesson meeting must be explicitly added in Telegram before it is processed.</li>
        <li>Cloud recording and audio transcript data must be available in Zoom for transcript-based reports.</li>
        <li>The app does not process every Zoom meeting automatically.</li>
      </ul>

      <h2>Using the App</h2>
      <h3>Connect Zoom</h3>
      <ol>
        <li>Open the Telegram bot.</li>
        <li>Send <code>/connect_zoom</code>.</li>
        <li>Complete the Zoom OAuth authorization flow.</li>
      </ol>

      <h3>Add a Zoom meeting</h3>
      <ol>
        <li>Copy the Zoom meeting link for the lesson you want to process.</li>
        <li>Open the student or group in the Telegram teacher cabinet and add the meeting under Zoom.</li>
        <li>The app will use the connected Zoom account to access available data for that specific meeting.</li>
      </ol>

      <h3>Receive lesson follow-up</h3>
      <p>
        After Zoom makes the lesson data available, English Tutor AI prepares lesson follow-up for the tutor.
        The tutor receives the result in Telegram when processing is complete.
      </p>

      <h3>Review vocabulary cards</h3>
      <p>
        Tutors can open the teacher WebApp from Telegram to review new vocabulary cards, edit text,
        delete unwanted cards, add words manually, and publish approved cards to students.
      </p>

      <h3>Student flashcard practice</h3>
      <p>
        Students open the student WebApp from Telegram to study published vocabulary with flip cards.
        The student first sees the English word or phrase, taps to reveal the Russian translation,
        and marks the card as <strong>Не знаю</strong>, <strong>Ещё учу</strong>, or <strong>Знаю</strong>.
      </p>

      <h2>Troubleshooting</h2>
      <ul>
        <li>If Zoom is not connected, send <code>/connect_zoom</code> again in Telegram.</li>
        <li>If the meeting is not processed, check the linked meeting on the student or group page.</li>
        <li>If lesson data is unavailable, check that the connected Zoom account has access to the meeting data.</li>
        <li>
          If transcript-based reports are missing, check that cloud recording and audio transcription are enabled.
        </li>
        <li>
          If access was changed in Zoom, disconnect and reconnect Zoom with <code>/disconnect_zoom</code>
          and <code>/connect_zoom</code>.
        </li>
      </ul>

      <h2>Removing the App</h2>
      <ul>
        <li>Send <code>/disconnect_zoom</code> in Telegram to remove the Zoom connection from English Tutor AI.</li>
        <li>You can also remove the app from your Zoom account in Zoom Marketplace settings.</li>
        <li>After removal, English Tutor AI will no longer use that Zoom authorization for new lesson processing.</li>
      </ul>

      <h2>Requesting data deletion</h2>
      <p>
        To request deletion of stored service data, contact support through the Telegram bot:
        <a href="https://t.me/EnglishTutorHelperAIBot">https://t.me/EnglishTutorHelperAIBot</a>.
      </p>

      <h2>Data handling</h2>
      <p>
        The app only processes meetings explicitly added by the tutor, does not store video recordings,
        and deletes source lesson data after processing. Generated reports, vocabulary cards, and service
        records needed to operate the app may be stored.
      </p>
        """,
    )
