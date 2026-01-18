#!/usr/bin/env python3
"""
Author: Jesse Melo

This script is used for sending batch emails based on values in a CSV file.
The emails can be templated since there is lots of data available in CSV files.

"""
import df_utils
import piemail

import sys
import argparse
import pandas as pd

# ---------------- Config ----------------
REQUIRED_FIELDS = {
    "First Name",
    "Last Name",
    "Email",
    "User ID",
    "Vsphere Password"
}

# Example email templates
SUBJECT_TEMPLATE = "Fleming Rancher VM credentials for {First Name} {Last Name}"
BODY_TEXT_TEMPLATE = ("Hello {first_name},\n\n"
    "Your Rancher account has been created successfully. Below are your login details:\n\n"
    "Username: {userid}\n"
    "Temporary Password: {vsphere_password}\n\n"
    "To get started and learn how to access your virtual machines in Rancher, "
    "please follow the Getting Started guide at the link below:\n"
    "https://bit.ly/3LNSpWe\n\n"
    "Once you are ready to log in, you can access Rancher here:\n"
    "https://rancher.vcenter.local/dashboard/home\n\n"
    "Important:\n"
    "You can only log in to Rancher when you are connected to the Fleming College network. "
    "This means you must either:\n"
    "- Be on the Fleming College network directly, or\n"
    "- Install and configure the GlobalProtect VPN to connect to the Fleming College network\n\n"
    "Instructions for installing and configuring GlobalProtect are available here:\n"
    "https://bit.ly/49r8wCb\n\n"
    "Best regards,\n"
    "Jesse Melo\n\n"
    "---\n"
    "Powered by Python and PieMail\n"
    "Check out PieMail on GitHub: https://github.com/profMelo/PieMail\n"
)

BODY_HTML_TEMPLATE = ( 
"""<!DOCTYPE html>
<html>
  <body style="font-family: Arial, Helvetica, sans-serif; color: #333;">
    <p>Hello <strong>{first_name}</strong>,</p>

    <p>Your Rancher account has been created successfully. Below are your login details:</p>

    <table style="border-collapse: collapse; margin-bottom: 12px;">
      <tr>
        <td style="padding: 4px 8px;"><strong>Username:</strong></td>
        <td style="padding: 4px 8px;">{userid}</td>
      </tr>
      <tr>
        <td style="padding: 4px 8px;"><strong>Temporary Password:</strong></td>
        <td style="padding: 4px 8px;">{vsphere_password}</td>
      </tr>
    </table>

    <p>
      To get started and learn how to access your virtual machines in Rancher, please
      follow the Getting Started guide at the link below:
    </p>

    <p>
      <a href="https://bit.ly/3LNSpWe">https://bit.ly/3LNSpWe</a>
    </p>

    <p>When you are ready to log in, you can access Rancher here:</p>

    <p>
      <a href="https://rancher.vcenter.local/dashboard/home">
        https://rancher.vcenter.local/dashboard/home
      </a>
    </p>

    <p><strong>Important:</strong></p>
    <p>
      You can only log in to Rancher when connected to the Fleming College network.
      This means you must either be on the Fleming College network directly or install
      and configure the GlobalProtect VPN.
    </p>

    <p>
      Instructions for installing and configuring GlobalProtect are available here:<br />
      <a href="https://bit.ly/49r8wCb">https://bit.ly/49r8wCb</a>
    </p>

    <p>
      Best regards,<br />
      Jesse Melo
    </p>

    <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;" />

    <p style="font-size: 0.9em; color: #666;">
      Powered by Python and <a href="https://github.com/profMelo/PieMail">PieMail</a><br />
      Check out PieMail at <a href="https://github.com/profMelo/PieMail">GitHub.com/profMelo/PieMail</a>
    </p>
  </body>
</html>
"""
)


def main():
    sent: int = 0
    skipped: int = 0
    failed: int = 0

    parser = argparse.ArgumentParser(
        description="Send credential emails using Microsoft Graph (delegated PKCE, no client secret)"
    )

    # inputFilename argument
    parser.add_argument(
        "inputFilename",
        help="Input file name, if a filename is not provided then the script will attempt to read from stdin"
    )

    parser.add_argument(
        "-d", "--dry-run",
        action="store_true",
        help="Do not send emails, just print what would be sent",
    )

    args = parser.parse_args()

    # -------------------------
    # Read CSV into DataFrame
    # -------------------------
    df: pd.DataFrame = df_utils.df_csv_to_dataframe(args.inputFilename)

    if df.empty:
        print(f"Failed to process CSV file {args.inputFilename}. Exiting script", file=sys.stderr)
        parser.print_help()
        sys.exit(-1)

    # -------------------------
    # Build payloads
    # -------------------------
    try:
        payloads, skipped_df = piemail.build_batch_email_payloads(
            df=df,
            required_fields=REQUIRED_FIELDS,
            subject_template=SUBJECT_TEMPLATE,
            body_text_template=BODY_TEXT_TEMPLATE,
            body_html_template=BODY_HTML_TEMPLATE,
        )
    except (ValueError, KeyError) as e:
        print(f"Error processing email payloads: {e}", file=sys.stderr)
        sys.exit(-1)

    skipped = len(skipped_df)

    # -------------------------
    # Dry-run or send emails
    # -------------------------
    if args.dry_run:
        print("\n--- DRY RUN PAYLOADS ---")
        for payload in payloads:
            print(payload)
        sent = len(payloads)
        failed = 0
    else:
        # Send emails with retry and rate limit
        try:
            # You can adjust retry and rate_limit_per_sec as needed
            sent, failed = piemail.send_email_payloads(
                payloads,
                retry=2,
                rate_limit_per_sec=10
            )
        except Exception as e:
            print(f"Error sending emails: {e}", file=sys.stderr)
            sys.exit(-1)

    # -------------------------
    # Print summary
    # -------------------------
    print("\nEmail Summary:", file=sys.stderr)
    print(f"  Skipped rows due to validation/template errors: {skipped}", file=sys.stderr)
    print(f"  Sent emails: {sent}", file=sys.stderr)
    print(f"  Failed emails: {failed}", file=sys.stderr)


if __name__ == "__main__":
    main()
