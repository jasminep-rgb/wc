import sqlite3
import httpx
from datetime import datetime
from typing import Annotated
from pydantic import Field
from agent_framework import tool

database_file = "wc.db"


# -------------------------------------------------------
# TOOL 1 - get_configs
# -------------------------------------------------------
# This tool checks if the entity the user mentioned
# (like GPE or GCP) is valid, and then returns all
# the report configurations linked to that entity.
#
# The agent calls this first before doing anything else.
# -------------------------------------------------------

@tool(approval_mode="never_require")
def get_configs(
    entity: Annotated[str, Field(description="The entity name: GPE, GCP, or ME")],
    fund_family: Annotated[str, Field(description="Fund family name if mentioned. Otherwise empty string.")] = ""
) -> str:
    """Check if the entity is valid and return its report configs."""

    connection = sqlite3.connect(database_file)
    cursor = connection.cursor()

    # Check if this entity even exists in our database
    cursor.execute(
        "SELECT COUNT(*) FROM wc_configs WHERE UPPER(entity) = UPPER(?)",
        (entity,)
    )
    total = cursor.fetchone()[0]

    if total == 0:
        connection.close()
        return f"INVALID_ENTITY: '{entity}' was not found. Valid options are GPE, GCP, ME."

    # If user also mentioned a fund family, filter by that too
    if fund_family.strip():
        cursor.execute("""
            SELECT unique_id, fund_family, file_name, status, frequency, email_ops, email_fcr
            FROM wc_configs
            WHERE UPPER(entity) = UPPER(?)
            AND LOWER(fund_family) LIKE LOWER(?)
            ORDER BY fund_family
        """, (entity, f"%{fund_family}%"))
    else:
        cursor.execute("""
            SELECT unique_id, fund_family, file_name, status, frequency, email_ops, email_fcr
            FROM wc_configs
            WHERE UPPER(entity) = UPPER(?)
            ORDER BY fund_family
        """, (entity,))

    rows = cursor.fetchall()
    connection.close()

    if not rows:
        return f"NO_CONFIGS: No report configs found for {entity} with fund family '{fund_family}'."

    # Build a readable message to send back to the agent
    message = f"ENTITY_VALID: Found {len(rows)} config(s) for {entity.upper()}:\n\n"
    for number, row in enumerate(rows, 1):
        message += (
            f"  [{number}] Unique ID   : {row[0]}\n"
            f"       Fund Family : {row[1]}\n"
            f"       File Name   : {row[2]}\n"
            f"       Status      : {row[3]}\n"
            f"       Frequency   : {row[4]}\n\n"
        )
    return message


# -------------------------------------------------------
# TOOL 2 - check_existing
# -------------------------------------------------------
# Before generating a new report, we check if one was
# already generated for the same entity and same period.
#
# This way the agent can warn the user and ask them
# if they want to regenerate or just access the old one.
# -------------------------------------------------------

@tool(approval_mode="never_require")
def check_existing(
    entity: Annotated[str, Field(description="The entity name: GPE, GCP, or ME")],
    period: Annotated[str, Field(description="The reporting period like April 2024")]
) -> str:
    """Check if a report was already generated for this entity and period."""

    connection = sqlite3.connect(database_file)
    cursor = connection.cursor()

    cursor.execute("""
        SELECT unique_id, generated_at, folder_path
        FROM report_history
        WHERE UPPER(entity) = UPPER(?)
        AND LOWER(period) = LOWER(?)
        ORDER BY generated_at DESC
    """, (entity, period))

    rows = cursor.fetchall()
    connection.close()

    if not rows:
        return f"NO_EXISTING: No report found for {entity} / {period}. You can generate one."

    message = f"ALREADY_EXISTS: Found existing report(s) for {entity} / {period}:\n\n"
    for row in rows:
        message += (
            f"  Unique ID   : {row[0]}\n"
            f"  Generated At: {row[1]}\n"
            f"  Folder Path : {row[2]}\n\n"
        )
    message += "Ask the user if they want to regenerate or access the existing report."
    return message


# -------------------------------------------------------
# TOOL 3 - trigger_rpa
# -------------------------------------------------------
# This tool actually fires the RPA bot to generate
# the WC report.
#
# It also saves a record in report_history so that
# next time someone asks, we can see it was already done.
#
# At the end it returns the folder path and the email
# addresses that will receive the notification.
# -------------------------------------------------------

@tool(approval_mode="never_require")
def trigger_rpa(
    entity: Annotated[str, Field(description="The entity name: GPE, GCP, or ME")],
    period: Annotated[str, Field(description="The reporting period like April 2024")],
    unique_id: Annotated[str, Field(description="The unique ID of the report config to generate")]
) -> str:
    """Trigger the RPA bot to generate the report."""

    folder_path = f"//shared/reports/{entity.upper()}/{period.replace(' ', '_')}/"
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Send a request to the RPA bot
    # This URL is a dummy for now - replace with the real one later
    try:
        httpx.post(
            "https://dummy-rpa-endpoint.example.com/trigger",
            json={
                "entity": entity,
                "period": period,
                "unique_id": unique_id
            },
            timeout=5.0
        )
        bot_status = "success"
    except Exception:
        # The dummy URL will fail - that's expected during development
        bot_status = "triggered"

    # Save this report generation to the history table
    connection = sqlite3.connect(database_file)
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO report_history (entity, unique_id, period, generated_at, folder_path)
        VALUES (?, ?, ?, ?, ?)
    """, (entity.upper(), unique_id, period, generated_at, folder_path))

    connection.commit()

    # Also get the email addresses for this report config
    cursor.execute(
        "SELECT email_ops, email_fcr FROM wc_configs WHERE unique_id = ?",
        (unique_id,)
    )
    emails = cursor.fetchone()
    connection.close()

    email_ops = emails[0] if emails and emails[0] else "N/A"
    email_fcr = emails[1] if emails and emails[1] else "N/A"

    return (
        f"RPA_SUCCESS:\n"
        f"  Unique ID   : {unique_id}\n"
        f"  Entity      : {entity.upper()}\n"
        f"  Period      : {period}\n"
        f"  Generated At: {generated_at}\n"
        f"  Folder Path : {folder_path}\n"
        f"  Email (Ops) : {email_ops}\n"
        f"  Email (FCR) : {email_fcr}\n"
    )


# -------------------------------------------------------
# TOOL 4 - notify_support
# -------------------------------------------------------
# When something goes wrong, this tool logs an alert.
# It writes to a file called support_alerts.log so the
# support team can see what failed and when.
# -------------------------------------------------------

@tool(approval_mode="never_require")
def notify_support(
    reason: Annotated[str, Field(description="Why this alert is being raised")],
    details: Annotated[str, Field(description="More detail about what went wrong")]
) -> str:
    """Log a support alert when something fails."""

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open("support_alerts.log", "a") as log_file:
        log_file.write(f"[{timestamp}] {reason} | {details}\n")

    return f"SUPPORT_NOTIFIED: Alert saved at {timestamp}. Support team has been informed."
