import smtplib
import logging
from email.message import EmailMessage

from config import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_FROM_NAME

logger = logging.getLogger(__name__)


def is_configured():
    return bool(SMTP_USER and SMTP_PASSWORD and SMTP_FROM)


def send_email(to, subject, text_body, html_body=None):
    """Kirim email lewat SMTP. Return True kalau terkirim.

    Kalau SMTP belum dikonfigurasi, isi email di-log saja dan fungsi ini
    return False. Ini supaya alur reset password tetap bisa dites dan
    dikembangkan secara lokal tanpa kredensial apa pun.
    """
    if not is_configured():
        logger.warning(
            "SMTP belum dikonfigurasi, email tidak dikirim. To=%s Subject=%s\n%s",
            to, subject, text_body,
        )
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{SMTP_FROM_NAME} <{SMTP_FROM}>"
    message["To"] = to
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(SMTP_USER, SMTP_PASSWORD)
            smtp.send_message(message)
        return True
    except Exception:
        # Kegagalan kirim tidak boleh membocorkan ke pemanggil apakah suatu
        # email terdaftar atau tidak, jadi cukup dicatat di log.
        logger.exception("Gagal mengirim email ke %s", to)
        return False
