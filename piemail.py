#!/usr/bin/env python3
"""
Author: Jesse Melo
Python script for email templating and delivery utilities using Microsoft Graph OAuth.

This module provides end-to-end functionality for generating and sending
templated emails using Microsoft Graph with delegated (public client) OAuth
authentication. It is designed to support both single-email and batch-email
workflows driven by tabular data (e.g., pandas DataFrames).

Key features:
- Interactive OAuth authentication via Microsoft Graph (PKCE, no client secret)
- Robust string and schema normalization for reliable field matching
- Flexible template rendering with placeholder normalization and validation
- Detection of ambiguous field mappings caused by normalization collisions
- Batch email payload generation from DataFrame rows
- Retry and rate-limited email sending
- Graceful handling of incomplete or invalid input rows

The module delegates all normalization logic to
``df_utils.df_normalize_str`` to ensure consistent comparison behavior across
templates, field names, and DataFrame schemas.

Typical usage patterns include:
- Rendering and sending a single email from CLI arguments
- Generating personalized email payloads from a CSV or DataFrame
- Sending batched emails with validation, retry, and throttling

Module Usage Example:
    Render and send a single email:

        >>> templates = (
        ...     "Hello {first name}",
        ...     "Dear {first name}, your account is ready.",
        ...     "<p>Dear <strong>{first name}</strong>, your account is ready.</p>",
        ... )
        >>> fields = {
        ...     "First Name": "Jesse",
        ...     "email": "jesse@example.com",
        ... }
        >>> subject, body_text, body_html = render_templates(templates, fields)
        >>> payload = EmailPayload(
        ...     subject=subject,
        ...     body_text=body_text,
        ...     body_html=body_html,
        ...     recipient=fields["email"],
        ... )
        >>> authorized, account = mail_login()
        >>> if authorized:
        ...     send_mail(account, payload)

    Build and send batch emails from a DataFrame:

        >>> import pandas as pd
        >>> df = pd.read_csv("recipients.csv")
        >>> payloads, skipped = build_batch_email_payloads(
        ...     df,
        ...     required_fields={"first name", "email"},
        ...     subject_template="Welcome {first name}",
        ...     body_text_template="Hello {first name}, welcome aboard.",
        ...     body_html_template="<p>Hello <b>{first name}</b>, welcome aboard.</p>",
        ... )
        >>> sent, failed = send_email_payloads(
        ...     payloads,
        ...     retry=2,
        ...     rate_limit_per_sec=5.0,
        ... )
        >>> print(f"Sent={sent}, Failed={failed}, Skipped={len(skipped)}")

This module is intended to be used both as an importable library and as a
standalone script for testing or small-scale email dispatch.

"""
import df_utils

from O365 import Account, EnvTokenBackend
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import TypedDict, Hashable, Tuple

import re
import sys
import argparse
import time
import pandas as pd
import webbrowser
import urllib.parse


# --------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------

REDIRECT_HOST = "localhost"
REDIRECT_PORT = 8400
REDIRECT_PATH = "/callback"

CLIENT_ID = '804f7665-0da5-4cfa-bb02-8a7ba8a4cb65'
TENANT_ID = '06a77143-e151-4722-8efb-d5b7a0a53f54'

# --------------------------------------------------------------------
# Classes
# --------------------------------------------------------------------

# --------------------------------------------------------------------
# OAuth Callback Handler Class 
# --------------------------------------------------------------------
class OAuthCallbackHandler(BaseHTTPRequestHandler):
    auth_code = None
    r_url = None

    def do_GET(self):
        OAuthCallbackHandler.r_url = self.path
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != REDIRECT_PATH:
            self.send_response(404)
            self.end_headers()
            return

        qs = urllib.parse.parse_qs(parsed.query)
        if "code" in qs:
            OAuthCallbackHandler.auth_code = qs["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<h2>Authentication successful.</h2>You may close this window."
            )
        else:
            self.send_response(400)
            self.end_headers()

# --------------------------------------------------------------------
# EmailPayload Class
# --------------------------------------------------------------------
class EmailPayload(TypedDict):
    """Structured representation of an email."""
    subject: str
    body_text: str
    body_html: str
    recipient: str

# ============================================================
# String normalization
# ============================================================

def normalize_str(s: str, space_char: str | None = "") -> str:
    """
    Normalize a string for consistent comparison or key matching.

    Args:
        s: Input string.
        space_char: Replacement for whitespace, or None to preserve spaces.

    Returns:
        Normalized string.
    """

    #don't reinvent the wheel, this is just a wrapper function for now
    return df_utils.df_normalize_str(s, space_char)

# ============================================================
# Template validation 
# ============================================================

def render_templates(
    templates: Tuple[str, ...],
    fields: dict[str, str],
    *,
    normalized_compare: bool = True,
) -> Tuple[str, ...]:
    """
    Validate and render templates by resolving placeholders using provided fields.

    Placeholder contents and field names are normalized prior to
    comparison. The function validates all placeholders, detects ambiguous
    field normalization, and renders each template.

    Args:
        templates: Tuple of template strings of arbitrary length.
        fields: Mapping of field names to replacement values.
        normalized_compare: Whether to normalize placeholders and field names
            before comparison. Defaults to True.

    Returns:
        tuple[str, ...]: Rendered templates in the same order and count as the
        input ``templates``.

    Raises:
        ValueError:
            - If a placeholder cannot be matched to any field
            - If multiple field names normalize to the same value
    """
    # ------------------------------------------------------------------
    # Regex to extract placeholder contents: {<anything>}
    # ------------------------------------------------------------------
    placeholder_pattern = re.compile(r"\{([^{}]*)\}")

    # Collect all placeholders from all templates
    placeholders: set[str] = set()
    for template in templates:
        placeholders.update(placeholder_pattern.findall(template))

    # ------------------------------------------------------------------
    # Normalize field names and detect duplicates
    # ------------------------------------------------------------------
    normalized_field_map: dict[str, str] = {}
    duplicate_fields: dict[str, list[str]] = {}

    for field_name in fields:
        key = (
            normalize_str(field_name,"")
            if normalized_compare
            else field_name
        )

        if key in normalized_field_map:
            duplicate_fields.setdefault(
                key, [normalized_field_map[key]]
            )
            duplicate_fields[key].append(field_name)
        else:
            normalized_field_map[key] = field_name

    if duplicate_fields:
        details = ", ".join(
            f"{k}: {v}" for k, v in duplicate_fields.items()
        )
        raise ValueError(
            "Ambiguous field names after normalization: "
            f"{details}"
        )

    # ------------------------------------------------------------------
    # Resolve placeholders to field values
    # ------------------------------------------------------------------
    resolved_values: dict[str, str] = {}

    for placeholder in placeholders:
        lookup_key = (
            normalize_str(placeholder,"")
            if normalized_compare
            else placeholder
        )

        if lookup_key not in normalized_field_map:
            raise ValueError(
                f"Template placeholder '{placeholder}' does not match "
                f"any provided field name"
            )

        field_name = normalized_field_map[lookup_key]
        resolved_values[placeholder] = fields[field_name]

    # ------------------------------------------------------------------
    # Render templates
    # ------------------------------------------------------------------
    rendered_templates: tuple[str, ...] = tuple(
        template.format_map(resolved_values)
        for template in templates
    )

    return rendered_templates


# ============================================================
# Single Payload builder
# ============================================================

def build_email_payload(
    row: dict[str, str],
    *,
    subject_template: str,
    body_text_template: str,
    body_html_template: str,
) -> EmailPayload:
    """
    Build an EmailPayload from a row dictionary.

    Args:
        row: Row data keyed by normalized column names.
        subject_template: Normalized subject template.
        body_text_template: Normalized text body template.
        body_html_template: Normalized HTML body template.

    Returns:
        EmailPayload.
    """
    rendered_templates = render_templates((subject_template,body_text_template,body_html_template),row)
    return EmailPayload(
        subject=rendered_templates[0],
        body_text=rendered_templates[1],
        body_html=rendered_templates[2],
        recipient=str(row["email"]),
    )

# ============================================================
# Batch Payload Builder
# ============================================================

def build_batch_email_payloads(
    df: pd.DataFrame,
    required_fields: set[str],
    *,
    subject_template: str,
    body_text_template: str,
    body_html_template: str,
) -> tuple[list[EmailPayload], pd.DataFrame]:
    """
    Validate DataFrame, normalize schema, build email payloads.

    Args:
        df: Input DataFrame.
        required_fields: Required columns (pre-normalization).
        subject_template: Subject template.
        body_text_template: Text body template.
        body_html_template: HTML body template.

    Returns:
        Tuple of:
            - List of EmailPayloads
            - DataFrame of skipped rows
    """
    try:
        normalized_df = df_utils.df_normalize_cols(
            df,
            inplace=False,
            space_char="",
            autosuffix=False,
            strict=False
        )
    except df_utils.ColumnNormalizationError as e:
        normalized_df = e.normalized_df

    normalized_required = {
        normalize_str(f,"") for f in required_fields
    }

    missing = normalized_required - set(normalized_df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")

    payloads: list[EmailPayload] = []
    skipped_indices: list[Hashable] = []

    for idx, row in normalized_df.iterrows():
        row_dict = row.to_dict()

        #check to make sure that for this row all required columns have data
        if not all(str(row_dict.get(f, "")).strip() for f in normalized_required):
            skipped_indices.append(idx)
            continue

        payloads.append(
            build_email_payload(
                row_dict,
                subject_template=subject_template,
                body_text_template=body_text_template,
                body_html_template=body_html_template,
            )
        )

    return payloads, df.loc[skipped_indices]

# --------------------------------------------------------------------
# Send Single Email 
# --------------------------------------------------------------------
def send_mail(account:Account, message:EmailPayload):
    # Create and send the message
    m = account.new_message()
    m.to.add(message["recipient"])
    m.subject = message["subject"]
    if message["body_html"]:
        m.body = message["body_html"]
    else:
        m.body = message["body_text"]
    m.send()

# --------------------------------------------------------------------
# Send Batch Emails
# --------------------------------------------------------------------
def send_email_payloads(
    payloads: list[EmailPayload],
    *,
    retry: int = 0,
    rate_limit_per_sec: float | None = None,
) -> tuple[int, int]:
    """
    Send email payloads with retry and rate limiting.

    Args:
        payloads: List of EmailPayloads.
        retry: Retry attempts per email.
        rate_limit_per_sec: Max emails per second.

    Returns:
        Tuple of (sent_count, failed_count).
    """
    authorized, account = mail_login()
    if not authorized:
        raise RuntimeError("Email authorization failed")

    sent = 0
    failed = 0

    min_interval = 1.0 / rate_limit_per_sec if rate_limit_per_sec else 0.0
    last_send = 0.0

    for payload in payloads:
        attempts = 0

        while True:
            elapsed = time.monotonic() - last_send
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)

            try:
                send_mail(account, payload)
                last_send = time.monotonic()
                sent += 1
                break

            except Exception as exc:
                attempts += 1
                if attempts > retry:
                    failed += 1
                    print(
                        f"Failed to send to {payload['recipient']}: {exc}",
                        file=sys.stderr,
                    )
                    break

                time.sleep(1.0)

    return sent, failed

# --------------------------------------------------------------------
# Mail Login
# --------------------------------------------------------------------

def mail_login(timeout: int = 10) -> Tuple[bool, Account]:
    """
    Authenticate to Microsoft Graph using a publiuc OAuth flow.

    This function initiates a browser-based OAuth login if the account is not
    already authenticated. It runs a local HTTP server to receive the OAuth
    callback and waits for the authorization code. The wait loop enforces a
    configurable timeout to prevent indefinite blocking.

    Args:
        timeout (int, optional): Maximum number of seconds to wait for the
            OAuth callback before raising a TimeoutError. Defaults to 10.

    Returns:
        tuple[bool, Account]:
            - A boolean indicating whether authentication was successful.
            - The initialized O365 Account object.

    Raises:
        TimeoutError: If the OAuth callback is not received within the
            specified timeout.
    """
    # ------------------------------------------------------------------
    # Configuration for Microsoft Graph authentication
    # ------------------------------------------------------------------
    credentials = (CLIENT_ID)
    scopes = ["Mail.Send"]
    token_backend = EnvTokenBackend()

    # Create an Account object
    account = Account(
        credentials,  # type: ignore
        # NOTE:
        # Bug in O365 where credentials MUST be Tuple[str] for public auth,
        # but Account expects Tuple[str, str].
        # See: https://github.com/O365/python-o365/issues/1207
        auth_flow_type="public",
        tenant_id=TENANT_ID,
        token_backend=token_backend,
    )

    # ------------------------------------------------------------------
    # Authenticate if not already authenticated
    # ------------------------------------------------------------------
    if not account.is_authenticated:
        redirect_uri = f"http://{REDIRECT_HOST}:{REDIRECT_PORT}{REDIRECT_PATH}"

        # Generate authorization URL
        url, flow = account.con.get_authorization_url(
            requested_scopes=scopes,
            redirect_uri=redirect_uri,
        )

        # Start local HTTP server to receive OAuth callback
        httpd = HTTPServer(
            (REDIRECT_HOST, REDIRECT_PORT),
            OAuthCallbackHandler,
        )
        

        print("Opening browser for Microsoft sign-in...", file=sys.stderr)
        webbrowser.open(url)

        # Configure server timeout so handle_request() does not block forever
        # use 1 second to update every second in loop below
        httpd.timeout = 1
        start_time = time.monotonic()

        # ------------------------------------------------------------------
        # Wait loop for OAuth authorization code
        # ------------------------------------------------------------------
        while OAuthCallbackHandler.auth_code is None:
            elapsed = time.monotonic() - start_time

            # Status update for the console
            print(
                f"Waiting for OAuth callback... "
                f"{elapsed:.1f}s elapsed",
                file=sys.stderr,
                end="\r",
            )

            if elapsed >= timeout:
                httpd.server_close()
                error_string = f"Error: OAuth authentication timed out after {timeout:.1f} seconds"
                print(error_string, file=sys.stderr)
                raise TimeoutError(error_string)
                
            # Handle a single HTTP request (non-blocking due to timeout)
            httpd.handle_request()

        httpd.server_close()
        print(file=sys.stderr)  # Clear status line

        # ------------------------------------------------------------------
        # Exchange authorization code for access token
        # ------------------------------------------------------------------
        requested_url = OAuthCallbackHandler.r_url
        result = account.con.request_token(
            requested_url,
            flow=flow,
        )
    else:
        print("Already authenticated.", file=sys.stderr)
        result = True

    # ------------------------------------------------------------------
    # Final status output
    # ------------------------------------------------------------------
    if result:
        print("Authenticated successfully!", file=sys.stderr)
    else:
        print("Authentication failed.", file=sys.stderr)

    return result, account


# --------------------------------------------------------------------
# main function for testing module
# --------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Send credential emails using Microsoft Graph (delegated PKCE, no client secret)"
    )

    # email argument
    parser.add_argument(
        "email",
        metavar="someone@domain.ca",
        help="Recipient email address"
    )

    parser.add_argument(
        "-s", "--subject",
        type=str,
        default="Test",
        help="Email Subject"
    )

    parser.add_argument(
        "-b", "--body",
        type=str,
        default="This is a test email sent by py_email",
        help="Email Body"
    )

    args = parser.parse_args()

    if not args.email:
        parser.print_help
        sys.exit(-1)

    authorized, account = mail_login()

    if authorized:
        message = EmailPayload(
                    subject=args.subject,
                    body_text=args.body,
                    body_html="",
                    recipient=args.email
                )
        send_mail(account, message)

if __name__ == "__main__":
    main()
