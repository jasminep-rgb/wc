import sqlite3
import openpyxl

# These are just the file names we are working with
excel_file = "WC_Unbill_Report_Schedule_Nonprod_Org_exp_Class.xlsx"
database_file = "wc.db"


def create_database():

    # Open the database (creates the file if it doesn't exist)
    connection = sqlite3.connect(database_file)
    cursor = connection.cursor()

    # Create a table to store all the report configs from Excel
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS wc_configs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            entity      TEXT,
            fund_family TEXT,
            gl_bu       TEXT,
            unique_id   TEXT,
            file_name   TEXT,
            status      TEXT,
            frequency   TEXT,
            email_ops   TEXT,
            email_fcr   TEXT
        )
    """)

    # Create a table to track which reports have been generated
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS report_history (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            entity       TEXT,
            unique_id    TEXT,
            period       TEXT,
            generated_at TEXT,
            folder_path  TEXT
        )
    """)

    connection.commit()

    # Now open the Excel file and read each sheet
    workbook = openpyxl.load_workbook(excel_file, read_only=True)

    # The 3 sheets are GPE, GCP, ME
    # We loop through each sheet and save every row into the database
    count = 0
    for sheet_name in workbook.sheetnames:
        sheet = workbook[sheet_name]
        all_rows = list(sheet.iter_rows(values_only=True))

        # Row 0 is the header row, so we start from row 1
        for row in all_rows[1:]:

            # Skip rows that are completely empty
            if all(cell is None for cell in row):
                continue

            cursor.execute("""
                INSERT INTO wc_configs
                    (entity, fund_family, gl_bu, unique_id, file_name, status, frequency, email_ops, email_fcr)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                sheet_name,                          # GPE or GCP or ME
                row[1],                              # Fund Family column
                str(row[2]) if row[2] else "",       # GL BU column
                row[14],                             # Unique ID column
                row[13],                             # File Name column
                row[12],                             # Status column
                row[15],                             # Frequency column
                row[16],                             # Email Ops column
                row[17],                             # Email FCR column
            ))
            count += 1

    connection.commit()
    connection.close()
    print(f"Done! Saved {count} rows from Excel into the database.")
