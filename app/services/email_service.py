"""
Email Automation Service
========================
Discovers and emails the latest generated reports from the Data/ folder
(e.g., <date>_extra_km.xlsx, <date>_Violation.xlsx, Violation_Report.xlsx)
to designated recipients via SMTP (Gmail / Custom SMTP).

Usage:
    # Standalone execution
    python app/services/email_service.py --dry-run
    python app/services/email_service.py --date 30-09-2026
    python app/services/email_service.py --date 30-09-2026 --to "user1@autoriders.in,user2@autoriders.in"

    # In Python code
    from services.email_service import EmailService, send_daily_reports
    send_daily_reports(report_date="30-09-2026")
"""

import argparse
from email.header import Header
import logging
import mimetypes
import os
import smtplib
import sys
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import List, Optional, Tuple

# Ensure project root is in sys.path
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
    _APP_DIR = os.path.join(_PROJECT_ROOT, "app") if os.path.exists(os.path.join(_PROJECT_ROOT, "app")) else _PROJECT_ROOT
else:
    _SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))
    _APP_DIR = os.path.dirname(_SERVICES_DIR)
    _PROJECT_ROOT = os.path.dirname(_APP_DIR)

for _p in (_PROJECT_ROOT, _APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Load environment variables
from dotenv import load_dotenv
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"), override=True)

logger = logging.getLogger("gps_automation.email_service")
if not logger.handlers:
    _console = logging.StreamHandler(sys.stdout)
    _console.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S")
    )
    logger.addHandler(_console)
    logger.setLevel(logging.INFO)


class EmailService:
    """Service to discover report files and send them over Gmail/SMTP."""

    def __init__(
        self,
        smtp_server: Optional[str] = None,
        smtp_port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: Optional[bool] = None,
        sender_email: Optional[str] = None,
        default_recipients: Optional[List[str]] = None,
        default_cc: Optional[List[str]] = None,
    ):
        self.smtp_server = smtp_server or os.getenv("SMTP_SERVER", "smtp.gmail.com")
        
        # Port fallback: 587 (TLS) or 465 (SSL)
        port_env = os.getenv("SMTP_PORT", "587")
        try:
            self.smtp_port = smtp_port or int(port_env)
        except ValueError:
            self.smtp_port = 587

        # Credentials
        self.username = username or os.getenv("SMTP_USERNAME") or os.getenv("EMAIL_SENDER") or os.getenv("GMAIL_USER") or ""
        self.password = password or os.getenv("SMTP_PASSWORD") or os.getenv("EMAIL_PASSWORD") or os.getenv("GMAIL_APP_PASSWORD") or ""

        # TLS / SSL flag
        tls_env = os.getenv("SMTP_USE_TLS", "true").strip().lower()
        self.use_tls = use_tls if use_tls is not None else (tls_env not in ("false", "0", "no"))

        # Sender & Recipients
        self.sender_email = sender_email or os.getenv("EMAIL_FROM") or self.username
        
        to_env = os.getenv("EMAIL_TO") or os.getenv("EMAIL_RECIPIENTS") or ""
        self.default_recipients = default_recipients or [e.strip() for e in to_env.split(",") if e.strip()]

        cc_env = os.getenv("EMAIL_CC", "")
        self.default_cc = default_cc or [e.strip() for e in cc_env.split(",") if e.strip()]

        self.data_dir = os.path.join(_PROJECT_ROOT, "Data")
        self.result_dir = os.path.join(self.data_dir, "Result")
        self.violation_dir = os.path.join(self.data_dir, "Violation_Reports")

    # ─────────────────────────────────────────────────────────────────────────
    # File Discovery
    # ─────────────────────────────────────────────────────────────────────────

    def get_latest_data_files(self, report_date: Optional[str] = None) -> List[str]:
        """
        Discover latest output report files created inside Data/ folder.
        
        Args:
            report_date: Target date formatted DD-MM-YYYY (e.g., '30-09-2026').
                         If None, finds the most recently modified reports in Data/.
        
        Returns:
            List of absolute paths to the discovered files.
        """
        found_files: List[str] = []

        if report_date:
            clean_date = report_date.strip().replace("/", "-")
            logger.info(f"[EmailService] Searching for reports matching date: {clean_date}")

            # 1. Look for <date>_extra_km.xlsx in Data/Result
            if os.path.isdir(self.result_dir):
                target_result = os.path.join(self.result_dir, f"{clean_date}_extra_km.xlsx")
                if os.path.exists(target_result) and os.path.getsize(target_result) > 0:
                    found_files.append(target_result)

            # 2. Look for <date>_Violation.xlsx in Data/Violation_Reports
            if os.path.isdir(self.violation_dir):
                target_violation = os.path.join(self.violation_dir, f"{clean_date}_Violation.xlsx")
                if os.path.exists(target_violation) and os.path.getsize(target_violation) > 0:
                    found_files.append(target_violation)

                # Check if cumulative Violation_Report.xlsx exists
                cumulative_violation = os.path.join(self.violation_dir, "Violation_Report.xlsx")
                if os.path.exists(cumulative_violation) and os.path.getsize(cumulative_violation) > 0:
                    found_files.append(cumulative_violation)

        # If no report_date provided or nothing found with the specified date, find newest files
        if not found_files:
            logger.info("[EmailService] Discovering latest generated files by modification time...")
            latest_candidates = []

            # Check Data/Result
            if os.path.isdir(self.result_dir):
                res_files = [
                    os.path.join(self.result_dir, f)
                    for f in os.listdir(self.result_dir)
                    if f.endswith(".xlsx") and not f.startswith("~$")
                ]
                if res_files:
                    res_files.sort(key=os.path.getmtime, reverse=True)
                    latest_candidates.append(res_files[0])

            # Check Data/Violation_Reports
            if os.path.isdir(self.violation_dir):
                vio_files = [
                    os.path.join(self.violation_dir, f)
                    for f in os.listdir(self.violation_dir)
                    if f.endswith(".xlsx") and not f.startswith("~$") and f != "Violation_Report.xlsx"
                ]
                if vio_files:
                    vio_files.sort(key=os.path.getmtime, reverse=True)
                    latest_candidates.append(vio_files[0])

                # Also include cumulative report if present
                cum_file = os.path.join(self.violation_dir, "Violation_Report.xlsx")
                if os.path.exists(cum_file) and os.path.getsize(cum_file) > 0:
                    latest_candidates.append(cum_file)

            found_files = [f for f in latest_candidates if os.path.getsize(f) > 0]

        # Deduplicate while preserving order
        unique_files: List[str] = []
        for f in found_files:
            norm = os.path.abspath(f)
            if norm not in unique_files:
                unique_files.append(norm)

        logger.info(f"[EmailService] Discovered {len(unique_files)} report file(s) in Data/ folder:")
        for idx, f in enumerate(unique_files, 1):
            size_kb = os.path.getsize(f) / 1024
            logger.info(f"   {idx}. {os.path.basename(f)} ({size_kb:.1f} KB) -> {f}")

        return unique_files

    # ─────────────────────────────────────────────────────────────────────────
    # Email Construction
    # ─────────────────────────────────────────────────────────────────────────

    def _format_file_size(self, size_bytes: int) -> str:
        """Format bytes to human-readable size string."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.2f} MB"

    def _determine_category(self, filename: str) -> str:
        """Classify report category based on filename."""
        lower = filename.lower()
        if "extra_km" in lower:
            return "Extra KM Variance Report"
        elif "violation_report.xlsx" in lower:
            return "Cumulative Corporate Violation Summary"
        elif "violation" in lower:
            return "Daily Corporate Violation Report"
        elif "pbix" in lower:
            return "PowerBI Dashboard"
        return "Operational Report"

    def build_message(
        self,
        attachments: List[str],
        recipients: List[str],
        cc_recipients: Optional[List[str]] = None,
        report_date: Optional[str] = None,
        custom_subject: Optional[str] = None,
        custom_header_title: Optional[str] = None,
        custom_body_text: Optional[str] = None,
    ) -> EmailMessage:
        """Construct standard multipart EmailMessage with HTML and attachments."""
        msg = EmailMessage()

        date_display = report_date or datetime.now().strftime("%d-%m-%Y")
        prefix = os.getenv("EMAIL_SUBJECT_PREFIX", "[Autoriders] GPS Variance & Violation Reports")
        subject = custom_subject or f"{prefix} - {date_display}"
        header_title = custom_header_title or "Autoriders Daily Variance & Violation Reports"
        body_text_content = (
            custom_body_text
            or "Please find the latest daily variance and corporate vehicle violation reports attached for your review."
        )
        
        msg["Subject"] = subject
        msg["From"] = self.sender_email
        msg["To"] = ", ".join(recipients)
        if cc_recipients:
            msg["Cc"] = ", ".join(cc_recipients)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain="autoriders.in")

        # Summary information
        rows_text = []
        total_bytes = 0

        for f_path in attachments:
            bname = os.path.basename(f_path)
            f_size = os.path.getsize(f_path) if os.path.exists(f_path) else 0
            total_bytes += f_size
            f_size_str = self._format_file_size(f_size)
            category = self._determine_category(bname)
            rows_text.append(f"  • {bname:<35} | {category:<30} | {f_size_str}")

        total_size_str = self._format_file_size(total_bytes)
        now_str = datetime.now().strftime("%d-%m-%Y %H:%M:%S")

        # Plain text content
        plain_content = f"""{header_title}
Report Date: {date_display}
Delivered At: {now_str}

Hello,

{body_text_content}

Attached Files:
{chr(10).join(rows_text)}

This is an automated report generated by the Autoriders Variance Calculator Automation System.
"""

        # HTML content
        html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background-color: #F3F4F6; margin: 0; padding: 24px; color: #111827; }}
  .container {{ max-width: 600px; margin: 0 auto; background: #FFFFFF; border-radius: 8px; border: 1px solid #E5E7EB; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05); }}
  .header {{ background: #DC2626; color: #FFFFFF; padding: 20px 24px; }}
  .header h2 {{ margin: 0; font-size: 19px; font-weight: 600; letter-spacing: -0.025em; }}
  .content {{ padding: 24px; }}
  .meta-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 20px; padding: 14px; background: #F9FAFB; border-radius: 6px; border: 1px solid #E5E7EB; }}
  .meta-item {{ font-size: 13px; }}
  .meta-label {{ color: #6B7280; font-size: 11px; text-transform: uppercase; font-weight: 600; margin-bottom: 2px; }}
  .meta-value {{ color: #111827; font-weight: 600; }}
  .body-text {{ font-size: 14px; color: #374151; line-height: 1.6; margin: 0; }}
  .footer {{ background: #F9FAFB; padding: 16px 24px; font-size: 12px; color: #6B7280; border-top: 1px solid #E5E7EB; text-align: center; }}
</style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h2>{header_title}</h2>
    </div>
    <div class="content">
      <div class="meta-grid">
        <div class="meta-item">
          <div class="meta-label">Report Date</div>
          <div class="meta-value">{date_display}</div>
        </div>
        <div class="meta-item">
          <div class="meta-label">Delivered At</div>
          <div class="meta-value">{now_str}</div>
        </div>
      </div>

      <p class="body-text">
        Hello,
        <br><br>
        {body_text_content}
      </p>
    </div>
    <div class="footer">
      Automated email generated by Autoriders Variance Calculator Pipeline &bull; Do not reply directly to this automated email.
    </div>
  </div>
</body>
</html>
"""

        msg.set_content(plain_content)
        msg.add_alternative(html_content, subtype="html")

        # Attach files
        for f_path in attachments:
            if not os.path.exists(f_path):
                logger.warning(f"[EmailService] Skipping missing attachment: {f_path}")
                continue

            ctype, encoding = mimetypes.guess_type(f_path)
            if ctype is None or encoding is not None:
                ctype = "application/octet-stream"

            maintype, subtype = ctype.split("/", 1)
            filename = os.path.basename(f_path)

            with open(f_path, "rb") as fp:
                file_data = fp.read()

            msg.add_attachment(
                file_data,
                maintype=maintype,
                subtype=subtype,
                filename=filename,
            )

        return msg

    # ─────────────────────────────────────────────────────────────────────────
    # Sending Logic
    # ─────────────────────────────────────────────────────────────────────────

    def send_reports(
        self,
        report_date: Optional[str] = None,
        recipients: Optional[List[str]] = None,
        cc_recipients: Optional[List[str]] = None,
        dry_run: bool = False,
    ) -> bool:
        """
        Discover latest files in Data/ and send them via Gmail/SMTP.

        Args:
            report_date: Specific report date (DD-MM-YYYY). If None, finds latest reports.
            recipients: Explicit list of recipient email addresses. Defaults to env.
            cc_recipients: Explicit list of CC email addresses. Defaults to env.
            dry_run: If True, discovers files and validates MIME message without sending.

        Returns:
            bool: True if successful, False otherwise.
        """
        target_recipients = recipients or self.default_recipients
        target_cc = cc_recipients or self.default_cc

        if not target_recipients:
            logger.error("[EmailService] No recipients specified! Set EMAIL_TO in .env or pass --to.")
            return False

        # 1. Discover latest files
        attachments = self.get_latest_data_files(report_date=report_date)
        if not attachments:
            logger.warning("[EmailService] No output report files found in Data/ to send.")
            return False

        # 2. Check total size (Gmail has a 25MB attachment limit)
        total_bytes = sum(os.path.getsize(f) for f in attachments if os.path.exists(f))
        if total_bytes > 25 * 1024 * 1024:
            logger.warning(
                f"[EmailService] Total attachments size ({total_bytes / (1024*1024):.1f} MB) exceeds 25 MB limit! "
                "Gmail may reject this message."
            )

        # 3. Build email message
        try:
            msg = self.build_message(
                attachments=attachments,
                recipients=target_recipients,
                cc_recipients=target_cc,
                report_date=report_date,
            )
        except Exception as e:
            logger.error(f"[EmailService] Failed to assemble email message: {e}", exc_info=True)
            return False

        all_destinations = list(dict.fromkeys(target_recipients + target_cc))
        logger.info(
            f"[EmailService] Prepared email to: {', '.join(target_recipients)}"
            + (f" | CC: {', '.join(target_cc)}" if target_cc else "")
            + f" | Attachments: {len(attachments)}"
        )

        # 4. Dry Run check
        if dry_run:
            logger.info("[EmailService] [DRY RUN] Message built successfully. Skipping SMTP delivery.")
            print("\n" + "=" * 60)
            print(f"DRY RUN SUMMARY: Email ready for delivery")
            print(f"To:          {', '.join(target_recipients)}")
            if target_cc:
                print(f"CC:          {', '.join(target_cc)}")
            print(f"Subject:     {msg['Subject']}")
            print(f"Files ({len(attachments)}):")
            for a in attachments:
                print(f"  - {os.path.basename(a)} ({os.path.getsize(a) / 1024:.1f} KB)")
            print("=" * 60 + "\n")
            return True

        # 5. Connect and send via SMTP
        all_destinations = list(dict.fromkeys(target_recipients + target_cc))
        return self._dispatch_smtp(msg, all_destinations)

    # ─────────────────────────────────────────────────────────────────────────
    # SMTP Transport Dispatch Helper
    # ─────────────────────────────────────────────────────────────────────────

    def _dispatch_smtp(self, msg: EmailMessage, destinations: List[str]) -> bool:
        """Authenticate and send EmailMessage over SMTP/TLS/SSL."""
        if not self.username or not self.password:
            logger.error(
                "[EmailService] Missing SMTP credentials! Please set SMTP_USERNAME and SMTP_PASSWORD in .env."
            )
            return False

        logger.info(f"[EmailService] Connecting to SMTP server {self.smtp_server}:{self.smtp_port}...")
        smtp_timeout = int(os.getenv("SMTP_TIMEOUT_SECONDS", "120"))
        try:
            if self.smtp_port == 465 and not self.use_tls:
                # SSL connection directly
                with smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=smtp_timeout) as server:
                    server.login(self.username, self.password)
                    server.send_message(msg)
            else:
                # Standard STARTTLS connection (standard for Office365/Gmail port 587)
                with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=smtp_timeout) as server:
                    server.ehlo()
                    if self.use_tls:
                        server.starttls()
                        server.ehlo()
                    server.login(self.username, self.password)
                    server.send_message(msg)

            logger.info(f"[EmailService] [SUCCESS] Email successfully delivered to {len(destinations)} recipient(s)!")
            return True

        except smtplib.SMTPAuthenticationError as auth_err:
            logger.error(
                f"[EmailService] Authentication failed for {self.username}: {auth_err}\n"
                "Tip for Gmail: If using 2-Factor Authentication, generate an 'App Password' "
                "(https://myaccount.google.com/apppasswords) and put it in SMTP_PASSWORD."
            )
            return False
        except smtplib.SMTPConnectError as conn_err:
            logger.error(f"[EmailService] Could not connect to {self.smtp_server}:{self.smtp_port}: {conn_err}")
            return False
        except Exception as e:
            logger.error(f"[EmailService] Failed to send email: {e}", exc_info=True)
            return False

    # ─────────────────────────────────────────────────────────────────────────
    # Route Discovery & Dynamic State Delivery (Approach A: .env Only)
    # ─────────────────────────────────────────────────────────────────────────

    def discover_routes(self) -> List[dict]:
        """
        Parse all state routes dynamically defined in .env without backend code changes.
        Pattern: EMAIL_ROUTE_<STATE>_<PROPERTY> or ROUTE_<STATE>_<PROPERTY>
        
        Supported properties per state:
          - FILE / DIR / DIRECTORY / FILE_PATH / PATH
          - MAIL_TO / EMAIL_TO / TO / RECIPIENTS
          - EMAIL_CC / MAIL_CC / CC
          - EMAIL_SUBJECT_PREFIX / SUBJECT_PREFIX / SUBJECT
          - TITLE / HEADER
          - BODY / MESSAGE / BODY_TEXT
          - ENABLED / ACTIVE (default: true)
        """
        import re
        from dotenv import dotenv_values

        env_path = os.path.join(_PROJECT_ROOT, ".env")
        env_dict = {**os.environ, **dotenv_values(env_path)}

        suffix_map = {
            ("_ENABLED", "_IS_ACTIVE", "_ACTIVE"): "enabled",
            ("_FILE", "_DIR", "_DIRECTORY", "_FILE_PATH", "_PATH", "_FILENAME"): "file_path",
            ("_MAIL_TO", "_EMAIL_TO", "_TO", "_RECIPIENTS"): "to",
            ("_EMAIL_CC", "_MAIL_CC", "_CC"): "cc",
            ("_EMAIL_SUBJECT_PREFIX", "_SUBJECT_PREFIX", "_SUBJECT"): "subject",
            ("_TITLE", "_HEADER"): "title",
            ("_BODY", "_MESSAGE", "_BODY_TEXT"): "body_text",
            ("_ATTACH_DAILY", "_AUTO_BUNDLE", "_BUNDLE_DAILY"): "attach_daily",
        }

        routes_map: dict = {}

        for k, v in env_dict.items():
            if not v or not re.match(r"^(?:EMAIL_)?ROUTE_", k, flags=re.IGNORECASE):
                continue
            cleaned = re.sub(r"^(?:EMAIL_)?ROUTE_", "", k, flags=re.IGNORECASE)
            matched_prop = None
            route_id = None
            for suffixes, prop in suffix_map.items():
                for s in suffixes:
                    if cleaned.upper().endswith(s):
                        matched_prop = prop
                        route_id = cleaned[: -len(s)].strip("_").upper()
                        break
                if matched_prop:
                    break

            if route_id and matched_prop:
                routes_map.setdefault(route_id, {})[matched_prop] = str(v).strip()

        parsed_routes = []
        for r_id, props in sorted(routes_map.items()):
            file_path = props.get("file_path", "")
            to_raw = props.get("to", "")
            if not file_path or not to_raw:
                continue

            enabled_val = props.get("enabled", "true").lower()
            enabled = enabled_val not in ("false", "0", "no", "disabled")

            attach_daily_raw = props.get("attach_daily")
            attach_daily = (
                (attach_daily_raw.lower() in ("true", "1", "yes"))
                if attach_daily_raw is not None
                else None
            )

            recipients = [e.strip() for e in to_raw.split(",") if e.strip()]
            cc_raw = props.get("cc", "")
            cc_recipients = [e.strip() for e in cc_raw.split(",") if e.strip()] if cc_raw else []

            clean_name = r_id.replace("_", " ").title()
            subject_prefix = props.get("subject", f"[Autoriders] Daily Dashboard - {clean_name}")
            title = props.get("title", f"Autoriders Daily Dashboard - {clean_name}")
            body_text = props.get(
                "body_text",
                f"Please find the latest {clean_name} dashboard and daily operational reports attached for your review.",
            )

            parsed_routes.append({
                "route_id": r_id,
                "name": clean_name,
                "enabled": enabled,
                "file_path": file_path,
                "attach_daily": attach_daily,
                "recipients": recipients,
                "cc": cc_recipients,
                "subject": subject_prefix,
                "title": title,
                "body_text": body_text,
            })

        return parsed_routes

    def get_latest_report_date(self) -> str:
        """Find the newest report date from filenames in Data/Result or Data/Violation_Reports."""
        import re
        date_pattern = re.compile(r"(\d{2}[-/]\d{2}[-/]\d{4})")
        candidates = []
        for d in (self.result_dir, self.violation_dir):
            if not os.path.isdir(d):
                continue
            for f in os.listdir(d):
                m = date_pattern.search(f)
                if m:
                    d_str = m.group(1).replace("/", "-")
                    try:
                        dt = datetime.strptime(d_str, "%d-%m-%Y")
                        candidates.append((dt, d_str))
                    except ValueError:
                        pass
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            return candidates[0][1]
        return datetime.now().strftime("%d-%m-%Y")

    def resolve_route_attachments(
        self,
        file_path_pattern: str,
        report_date: Optional[str] = None,
    ) -> List[str]:
        """
        Resolve file paths, comma-separated lists, wildcard patterns, folders,
        and dynamic {DATE}/{LATEST} placeholders from .env into existing attachment paths.
        """
        import glob
        import re
        resolved = []

        # Target date for {DATE} and {LATEST} placeholder substitution
        target_date = (report_date or self.get_latest_report_date()).strip().replace("/", "-")
        
        # Split by comma or semicolon to support multiple files/patterns
        raw_items = [
            p.strip().strip('"').strip("'")
            for p in re.split(r"[,;]", file_path_pattern)
            if p.strip()
        ]

        for item in raw_items:
            # Substitute {DATE} / {LATEST}
            expanded_item = item.replace("{DATE}", target_date).replace("{date}", target_date)
            expanded_item = expanded_item.replace("{LATEST}", target_date).replace("{latest}", target_date)

            abs_path = expanded_item if os.path.isabs(expanded_item) else os.path.join(_PROJECT_ROOT, expanded_item)

            if os.path.isfile(abs_path):
                if os.path.getsize(abs_path) > 0:
                    resolved.append(os.path.abspath(abs_path))
            elif os.path.isdir(abs_path):
                for root, _, files in os.walk(abs_path):
                    for f in files:
                        if f.startswith("~$") or f.endswith(".tmp"):
                            continue
                        fp = os.path.join(root, f)
                        if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                            resolved.append(os.path.abspath(fp))
            elif any(c in expanded_item for c in ("*", "?", "[")):
                for match in glob.glob(abs_path):
                    if os.path.isfile(match) and not os.path.basename(match).startswith("~$"):
                        resolved.append(os.path.abspath(match))

        return list(dict.fromkeys(resolved))

    def send_single_route(
        self,
        route: dict,
        report_date: Optional[str] = None,
        dry_run: bool = False,
    ) -> bool:
        """Send dashboard / report files for a single state route."""
        route_id = route.get("route_id", "UNKNOWN")
        name = route.get("name", route_id)
        if not route.get("enabled", True):
            logger.info(f"[EmailService] Route '{route_id}' is disabled in .env. Skipping.")
            return False

        recipients = route.get("recipients", [])
        if not recipients:
            logger.error(f"[EmailService] Route '{route_id}' has no recipients specified. Skipping.")
            return False

        cc = route.get("cc", [])
        file_path = route.get("file_path", "")
        
        # 1. Resolve route-specific attachments (e.g. state .pbix)
        attachments = self.resolve_route_attachments(file_path, report_date=report_date)

        # 2. Method 1: Auto-Bundle latest daily Excel reports
        # Controlled by route property 'attach_daily' or global EMAIL_ATTACH_DAILY_REPORTS (default: true)
        global_bundle_env = os.getenv("EMAIL_ATTACH_DAILY_REPORTS", "true").strip().lower()
        global_bundle = global_bundle_env in ("true", "1", "yes")
        route_bundle = route.get("attach_daily")
        should_bundle = route_bundle if route_bundle is not None else global_bundle

        if should_bundle:
            daily_bundle = self.get_latest_data_files(report_date=report_date)
            added_bundle = [f for f in daily_bundle if f not in attachments]
            if added_bundle:
                logger.info(
                    f"[EmailService] Route '{route_id}': Auto-bundled {len(added_bundle)} latest daily report(s) "
                    f"into email attachments."
                )
                attachments.extend(added_bundle)

        if not attachments:
            logger.warning(f"[EmailService] Route '{route_id}': No attachment files found.")
            return False

        total_bytes = sum(os.path.getsize(f) for f in attachments if os.path.exists(f))
        if total_bytes > 25 * 1024 * 1024:
            logger.warning(
                f"[EmailService] Route '{route_id}' total attachments ({total_bytes / (1024*1024):.1f} MB) "
                "exceeds 25 MB limit! Gmail/SMTP may reject this message."
            )

        date_display = report_date or datetime.now().strftime("%d-%m-%Y")
        subject = f"{route.get('subject')} - {date_display}"

        try:
            msg = self.build_message(
                attachments=attachments,
                recipients=recipients,
                cc_recipients=cc,
                report_date=report_date,
                custom_subject=subject,
                custom_header_title=route.get("title"),
                custom_body_text=route.get("body_text"),
            )
        except Exception as e:
            logger.error(f"[EmailService] Route '{route_id}': Failed to assemble message: {e}", exc_info=True)
            return False

        logger.info(
            f"[EmailService] Route '{route_id}' ({name}): Prepared email to: {', '.join(recipients)}"
            + (f" | CC: {', '.join(cc)}" if cc else "")
            + f" | Attachments: {len(attachments)}"
        )

        if dry_run:
            logger.info(f"[EmailService] Route '{route_id}' [DRY RUN] Message built successfully. Skipping SMTP.")
            print("\n" + "=" * 60)
            print(f"DRY RUN SUMMARY: Route [{route_id}] ready for delivery")
            print(f"To:          {', '.join(recipients)}")
            if cc:
                print(f"CC:          {', '.join(cc)}")
            print(f"Subject:     {subject}")
            print(f"Files ({len(attachments)}):")
            for a in attachments:
                print(f"  - {os.path.basename(a)} ({os.path.getsize(a) / 1024:.1f} KB)")
            print("=" * 60 + "\n")
            return True

        all_destinations = list(dict.fromkeys(recipients + cc))
        return self._dispatch_smtp(msg, all_destinations)

    def send_all_routes(
        self,
        report_date: Optional[str] = None,
        dry_run: bool = False,
    ) -> dict:
        """Discover and send all enabled state routes configured in .env."""
        routes = self.discover_routes()
        if not routes:
            logger.warning("[EmailService] No state routes found in .env (keys starting with EMAIL_ROUTE_*).")
            return {}

        results: dict = {}
        enabled_count = sum(1 for r in routes if r["enabled"])
        logger.info(f"[EmailService] Found {len(routes)} configured route(s) in .env ({enabled_count} enabled).")

        for route in routes:
            r_id = route["route_id"]
            if not route["enabled"]:
                logger.info(f"[EmailService] Skipping disabled route: {r_id}")
                results[r_id] = False
                continue

            logger.info(f"[EmailService] Processing state route: {r_id}...")
            try:
                success = self.send_single_route(route=route, report_date=report_date, dry_run=dry_run)
                results[r_id] = success
            except Exception as e:
                logger.error(f"[EmailService] Route '{r_id}' failed unexpectedly: {e}", exc_info=True)
                results[r_id] = False

        summary_success = sum(1 for s in results.values() if s)
        logger.info(f"[EmailService] All routes finished. Sent {summary_success}/{enabled_count} enabled route(s).")
        return results


# ─────────────────────────────────────────────────────────────────────────────
# Convenience Functions for Pipeline Integration
# ─────────────────────────────────────────────────────────────────────────────

def send_daily_reports(
    report_date: Optional[str] = None,
    recipients: Optional[List[str]] = None,
    cc: Optional[List[str]] = None,
    dry_run: bool = False,
) -> bool:
    """
    Convenience wrapper to instantiate EmailService and send latest daily reports.
    """
    service = EmailService()
    return service.send_reports(
        report_date=report_date,
        recipients=recipients,
        cc_recipients=cc,
        dry_run=dry_run,
    )


def send_state_reports(
    route_id: Optional[str] = None,
    report_date: Optional[str] = None,
    dry_run: bool = False,
) -> dict:
    """
    Send dashboard/reports for state routes configured in .env.
    If route_id is provided (e.g. 'PUNE'), sends only that route.
    If route_id is None, sends all enabled routes.
    """
    service = EmailService()
    if route_id:
        routes = {r["route_id"].upper(): r for r in service.discover_routes()}
        target = routes.get(route_id.upper())
        if not target:
            logger.error(
                f"[EmailService] Route '{route_id}' not found in .env! Run --list-routes to view available routes."
            )
            return {route_id: False}
        return {route_id: service.send_single_route(target, report_date=report_date, dry_run=dry_run)}
    return service.send_all_routes(report_date=report_date, dry_run=dry_run)


# ─────────────────────────────────────────────────────────────────────────────
# CLI Entry Point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Autoriders GPS Reports & State Dashboards Email Automation Service"
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Report date in DD-MM-YYYY format (e.g. 30-09-2026). If omitted, finds latest reports.",
    )
    parser.add_argument(
        "--to",
        type=str,
        default=None,
        help="Comma-separated list of recipient email addresses (for standard daily reports).",
    )
    parser.add_argument(
        "--cc",
        type=str,
        default=None,
        help="Comma-separated list of CC recipient email addresses.",
    )
    parser.add_argument(
        "--route",
        type=str,
        default=None,
        help="Specific state route to send from .env (e.g. --route PUNE or --route MUMBAI).",
    )
    parser.add_argument(
        "--all-routes",
        action="store_true",
        help="Send emails for all enabled state routes defined in .env.",
    )
    parser.add_argument(
        "--list-routes",
        action="store_true",
        help="Display all state routes configured in .env and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Discover files and assemble the email without connecting to SMTP.",
    )

    args = parser.parse_args()
    service = EmailService()

    # Mode 1: List all routes defined in .env
    if args.list_routes:
        routes = service.discover_routes()
        print("\n" + "=" * 70)
        print(f"CONFIGURED STATE ROUTES IN .env ({len(routes)} found):")
        print("=" * 70)
        if not routes:
            print("  No routes defined yet. Add EMAIL_ROUTE_<STATE>_* in .env.")
        for r in routes:
            status = "ENABLED" if r["enabled"] else "DISABLED"
            print(f"- [{r['route_id']}] ({status})")
            print(f"    File/Dir: {r['file_path']}")
            print(f"    To:       {', '.join(r['recipients'])}")
            if r['cc']:
                print(f"    Cc:       {', '.join(r['cc'])}")
            print(f"    Subject:  {r['subject']}")
        print("=" * 70 + "\n")
        sys.exit(0)

    # Mode 2: Send specific or all state routes
    if args.route or args.all_routes:
        results = send_state_reports(
            route_id=args.route,
            report_date=args.date,
            dry_run=args.dry_run,
        )
        any_success = any(results.values())
        sys.exit(0 if any_success else 1)

    # Mode 3: Default fallback (Daily variance & violation reports)
    to_list = [e.strip() for e in args.to.split(",") if e.strip()] if args.to else None
    cc_list = [e.strip() for e in args.cc.split(",") if e.strip()] if args.cc else None

    success = service.send_reports(
        report_date=args.date,
        recipients=to_list,
        cc_recipients=cc_list,
        dry_run=args.dry_run,
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
