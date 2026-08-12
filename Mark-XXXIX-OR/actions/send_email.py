# actions/send_email.py
# Universal Email Sending & Replying Module for KANIX AI Base

import json
import smtplib
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formatdate, make_msgid

def get_base_dir() -> Path:
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

CONFIG_PATH = get_base_dir() / "config" / "api_keys.json"


def _load_email_config() -> dict:
    """Loads email settings from config/api_keys.json."""
    if not CONFIG_PATH.exists():
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {
                "email_address": data.get("email_address", ""),
                "email_app_password": data.get("email_app_password", ""),
                "smtp_server": data.get("smtp_server", "smtp.gmail.com"),
                "smtp_port": int(data.get("smtp_port", 587)),
                "imap_server": data.get("imap_server", "imap.gmail.com"),
            }
    except Exception as e:
        print(f"[SendEmail] Config read error: {e}")
        return {}


def read_inbox(limit: int = 5, unread_only: bool = True) -> list[dict]:
    """Reads recent emails from inbox via IMAP."""
    import imaplib
    import email
    from email.header import decode_header

    cfg = _load_email_config()
    sender = cfg.get("email_address", "")
    password = cfg.get("email_app_password", "")
    imap_server = cfg.get("imap_server", "imap.gmail.com")

    if not sender or not password:
        print("[SendEmail] ⚠️ Cannot read inbox: Email credentials missing in config/api_keys.json.")
        return []

    emails_list = []
    try:
        mail = imaplib.IMAP4_SSL(imap_server, 993, timeout=15)
        mail.login(sender, password)
        mail.select("inbox")

        search_criteria = "UNSEEN" if unread_only else "ALL"
        status, messages = mail.search(None, search_criteria)
        if status != "OK" or not messages[0]:
            mail.logout()
            return []

        email_ids = messages[0].split()
        latest_ids = email_ids[-limit:]

        for e_id in reversed(latest_ids):
            res, msg_data = mail.fetch(e_id, "(RFC822)")
            if res != "OK":
                continue

            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    # Decode subject
                    subject, encoding = decode_header(msg.get("Subject", ""))[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding or "utf-8", errors="ignore")
                    
                    # Decode from
                    from_, encoding = decode_header(msg.get("From", ""))[0]
                    if isinstance(from_, bytes):
                        from_ = from_.decode(encoding or "utf-8", errors="ignore")

                    msg_id = msg.get("Message-ID", "")
                    date_str = msg.get("Date", "")

                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            content_disposition = str(part.get("Content-Disposition"))
                            if content_type == "text/plain" and "attachment" not in content_disposition:
                                body = part.get_payload(decode=True).decode(errors="ignore")
                                break
                    else:
                        body = msg.get_payload(decode=True).decode(errors="ignore")

                    emails_list.append({
                        "id": e_id.decode(),
                        "from": from_,
                        "subject": subject,
                        "date": date_str,
                        "message_id": msg_id,
                        "body": body.strip()[:600]
                    })

        mail.logout()
    except Exception as e:
        print(f"[SendEmail] IMAP fetch error: {e}")

    return emails_list


def read_email_inbox(parameters: dict, player=None, speak=None) -> str:
    """
    Reads unread inbox emails and generates AI replies.

    Parameters:
        action (str): read | reply (default: read)
        limit (int, optional): Max emails to fetch (default: 5)
        auto_send (bool, optional): Automatically send AI generated replies (default: false)
        instruction (str, optional): Instruction for AI reply draft
    """
    from core.smart_router import route_llm_query

    params = parameters or {}
    action = params.get("action", "read").strip().lower()
    limit = int(params.get("limit", 5))
    auto_send = bool(params.get("auto_send", False))
    user_instruction = params.get("instruction", "").strip()

    cfg = _load_email_config()
    if not cfg.get("email_address") or not cfg.get("email_app_password"):
        err = "Email credentials missing. Please add 'email_address' and 'email_app_password' in config/api_keys.json."
        if speak: speak(err)
        return err

    print(f"[SendEmail] 📥 Action '{action}' on inbox (limit: {limit})...")
    if player: player.write_log(f"[email] Fetching inbox emails...")

    unread_emails = read_inbox(limit=limit, unread_only=True)
    if not unread_emails:
        msg = "You have no unread emails in your inbox, sir."
        if speak: speak(msg)
        return msg

    if action == "read" and not auto_send:
        summary_lines = [f"📥 Found {len(unread_emails)} unread email(s):\n"]
        for idx, em in enumerate(unread_emails, 1):
            summary_lines.append(f"[{idx}] From: {em['from']}\n    Subject: {em['subject']}\n    Snippet: {em['body'][:120]}...\n")
        
        result_text = "\n".join(summary_lines)
        if speak: speak(f"Sir, you have {len(unread_emails)} unread email{'s' if len(unread_emails) > 1 else ''}.")
        return result_text

    # Action: Reply
    reply_results = []
    for em in unread_emails:
        prompt = f"""You are a professional executive assistant.
Draft a polite, concise, and helpful reply to this email:

From: {em['from']}
Subject: {em['subject']}
Body Snippet: {em['body']}

User's custom instruction (if any): {user_instruction or 'None'}

Rules:
- Keep reply under 3 short sentences.
- Be professional and helpful.
- Output ONLY the reply body text.

Reply:"""
        res = route_llm_query(prompt, system_prompt="You are a professional email assistant.")
        reply_body = res.get("text", "").strip()

        # Extract email address from 'From' header
        import re
        match = re.search(r'[\w\.-]+@[\w\.-]+', em['from'])
        recipient_email = match.group(0) if match else em['from']

        if auto_send and reply_body:
            send_res = send_email({
                "to_email": recipient_email,
                "subject": f"Re: {em['subject']}",
                "body": reply_body,
                "reply_to_msg_id": em['message_id']
            }, player=player)
            reply_results.append(f"✅ Replied to {em['from']} (Subject: Re: {em['subject']})\n    Sent: {reply_body}")
        else:
            reply_results.append(f"📝 Drafted Reply for {em['from']} (Subject: Re: {em['subject']}):\n    Draft: {reply_body}\n    Recipient: {recipient_email}\n    MsgID: {em['message_id']}")

    final_report = f"📥 Processed {len(unread_emails)} unread email(s):\n\n" + "\n\n".join(reply_results)
    if speak:
        if auto_send:
            speak(f"Sir, I have automatically sent replies to {len(unread_emails)} unread emails.")
        else:
            speak(f"Sir, I have drafted replies for {len(unread_emails)} unread emails.")
    return final_report


def send_email(parameters: dict, player=None) -> str:
    """
    Sends or replies to an email via SMTP.

    Parameters:
        to_email (str): Recipient email address
        subject (str): Email subject line
        body (str): Content of the email
        reply_to_msg_id (str, optional): Message ID if replying to an existing email thread
        sender_email (str, optional): Override default sender email
        app_password (str, optional): Override default app password
    """
    params = parameters or {}
    to_email = (params.get("to_email") or params.get("recipient") or params.get("hr_email") or "").strip()
    subject = params.get("subject", "").strip()
    body = params.get("body", "").strip()
    reply_to_msg_id = params.get("reply_to_msg_id", "").strip()

    if not to_email:
        return "Please specify the recipient email address, sir."
    if not body:
        return "Please specify the email body content, sir."

    cfg = _load_email_config()
    sender = params.get("sender_email") or cfg.get("email_address", "")
    password = params.get("app_password") or cfg.get("email_app_password", "")
    smtp_server = cfg.get("smtp_server", "smtp.gmail.com")
    smtp_port = cfg.get("smtp_port", 587)

    if not sender or not password:
        err_msg = (
            "Email credentials missing. Please set 'email_address' and 'email_app_password' "
            "in config/api_keys.json to send emails."
        )
        print(f"[SendEmail] ⚠️ {err_msg}")
        if player:
            player.write_log(f"[email] ❌ {err_msg}")
        return err_msg

    if not subject:
        subject = "Message from KANIX AI Assistant"

    if reply_to_msg_id and not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    msg = MIMEMultipart()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()

    if reply_to_msg_id:
        msg["In-Reply-To"] = reply_to_msg_id
        msg["References"] = reply_to_msg_id

    msg.attach(MIMEText(body, "plain", "utf-8"))

    print(f"[SendEmail] 📧 Sending email to {to_email} | Subject: '{subject}'")
    if player:
        player.write_log(f"[email] Sending to {to_email}...")

    try:
        server = smtplib.SMTP(smtp_server, smtp_port, timeout=15)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender, password)
        server.sendmail(sender, [to_email], msg.as_string())
        server.quit()

        result = f"Email successfully sent to {to_email}."
        print(f"[SendEmail] ✅ {result}")
        if player:
            player.write_log(f"[email] ✅ {result}")
        return result

    except smtplib.SMTPAuthenticationError:
        err = "SMTP Authentication failed. Please check your email and App Password."
        print(f"[SendEmail] ❌ {err}")
        if player:
            player.write_log(f"[email] ❌ {err}")
        return err
    except Exception as e:
        err = f"Failed to send email: {e}"
        print(f"[SendEmail] ❌ {err}")
        if player:
            player.write_log(f"[email] ❌ {err}")
        return err

