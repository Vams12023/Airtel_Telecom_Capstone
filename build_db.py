from pathlib import Path
import sqlite3
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUTS = BASE / "outputs"
DB_PATH = DATA / "care.db"
TEMP_DB_PATH = DATA / "care_build_tmp.db"

OUTPUTS.mkdir(exist_ok=True)

# Build separately so a failed rebuild cannot destroy the existing database.
if TEMP_DB_PATH.exists():
    TEMP_DB_PATH.unlink()

con = sqlite3.connect(TEMP_DB_PATH)
con.execute("PRAGMA foreign_keys = ON")

try:
    # 1. Create the five tables.
    schema = (BASE / "schema.sql").read_text(encoding="utf-8")
    con.executescript(schema)

    # 2. Read the source datasets.
    plans = pd.read_csv(DATA / "plans.csv")
    subscribers = pd.read_csv(DATA / "clean" / "subscribers.csv")
    agents = pd.read_csv(DATA / "agents.csv")
    tickets = pd.read_csv(DATA / "clean" / "tickets.csv")
    usage = pd.read_csv(DATA / "clean" / "monthly_usage.csv")

    # 3. Keep only the required subscriber columns.
    # The *_imputed bookkeeping columns must not enter the database.
    subscriber_columns = [
        "subscriber_id", "name", "phone", "city", "plan_id",
        "contract", "tenure_months", "monthly_charges_inr",
        "support_calls_30d", "autopay", "signup_date",
        "cancellation_reason", "retention_offer_declined", "churned"
    ]
    subscribers = subscribers[subscriber_columns].copy()

    # 4. Convert autopay Yes/No into 1/0.
    subscribers["autopay"] = subscribers["autopay"].map(
        {"Yes": 1, "No": 0}
    )

    # 5. Load parent tables before child tables.
    plans.to_sql("plans", con, if_exists="append", index=False)
    agents.to_sql("agents", con, if_exists="append", index=False)
    subscribers.to_sql("subscribers", con, if_exists="append", index=False)
    tickets.to_sql("tickets", con, if_exists="append", index=False)
    usage.to_sql("monthly_usage", con, if_exists="append", index=False)

    # 6. Save database row counts.
    table_names = [
        "plans", "subscribers", "agents", "tickets", "monthly_usage"
    ]

    counts = []
    for table in table_names:
        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        counts.append({"table": table, "rows": count})

    counts_df = pd.DataFrame(counts)
    counts_df.to_csv(OUTPUTS / "db_counts.csv", index=False)

    print("DATABASE CREATED SUCCESSFULLY")
    print(counts_df.to_string(index=False))
    print(
        "Foreign keys enabled:",
        con.execute("PRAGMA foreign_keys").fetchone()[0]
    )

    # ---------------------------------------------------------
    # 7. Test database constraints.
    # Every test runs inside a savepoint and is rolled back.
    # ---------------------------------------------------------

    test_results = []
    test_outcomes = []

    def run_insert_test(
        test_name, sql, params, expected_fragment=None,
        verify_defaults=False
    ):
        con.execute("SAVEPOINT constraint_test")

        raised = False
        message = ""

        try:
            con.execute(sql, params)

            if verify_defaults:
                values = con.execute(
                    """
                    SELECT country, support_calls_30d
                    FROM subscribers
                    WHERE subscriber_id = ?
                    """,
                    (params[0],)
                ).fetchone()

                message = (
                    f"country={values[0]};"
                    f"support_calls_30d={values[1]}"
                )
                passed = values == ("India", 0)

            else:
                message = "NO ERROR: insert unexpectedly succeeded"
                passed = False

        except sqlite3.IntegrityError as error:
            raised = True
            message = str(error)

            if verify_defaults:
                passed = False
            else:
                passed = (
                    expected_fragment is not None
                    and expected_fragment in message
                )

        finally:
            # Undo the test insert, whether it succeeded or failed.
            con.execute("ROLLBACK TO constraint_test")
            con.execute("RELEASE constraint_test")

        test_results.append({
            "test": test_name,
            "raised": raised,
            "message": message
        })
        test_outcomes.append((test_name, passed))

    # Common subscriber insert SQL.
    subscriber_sql = """
        INSERT INTO subscribers (
            subscriber_id, name, phone, city, plan_id, contract,
            tenure_months, monthly_charges_inr, support_calls_30d,
            autopay, signup_date, cancellation_reason,
            retention_offer_declined, churned
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    # Test 1: A plan that does not exist.
    run_insert_test(
        "fk_unknown_plan",
        subscriber_sql,
        (
            "TEST_FK_PLAN", "Test User", "TEST_PHONE_01",
            "Test City", "P99", "month-to-month",
            12, 499.0, 0, 0, "2026-01-01",
            None, 0, 0
        ),
        "FOREIGN KEY constraint failed"
    )

    # Test 2: A duplicate primary key.
    run_insert_test(
        "pk_duplicate",
        subscriber_sql,
        (
            "S0001", "Duplicate User", "TEST_PHONE_PK",
            "Test City", "P01", "month-to-month",
            12, 499.0, 0, 0, "2026-01-01",
            None, 0, 0
        ),
        "UNIQUE constraint failed: subscribers.subscriber_id"
    )

    # Test 3: A phone number already used by another subscriber.
    existing_phone = con.execute(
        "SELECT phone FROM subscribers LIMIT 1"
    ).fetchone()[0]

    run_insert_test(
        "unique_phone",
        subscriber_sql,
        (
            "TEST_UNIQUE_PHONE", "Test User", existing_phone,
            "Test City", "P01", "month-to-month",
            12, 499.0, 0, 0, "2026-01-01",
            None, 0, 0
        ),
        "UNIQUE constraint failed: subscribers.phone"
    )

    # Test 4: A missing required name.
    run_insert_test(
        "not_null_name",
        subscriber_sql,
        (
            "TEST_NULL_NAME", None, "TEST_PHONE_NULL",
            "Test City", "P01", "month-to-month",
            12, 499.0, 0, 0, "2026-01-01",
            None, 0, 0
        ),
        "NOT NULL constraint failed: subscribers.name"
    )

    # Test 5: A ticket for a subscriber who does not exist.
    valid_agent = con.execute(
        "SELECT agent_id FROM agents LIMIT 1"
    ).fetchone()[0]

    ticket_sql = """
        INSERT INTO tickets (
            ticket_id, subscriber_id, created_at, category,
            channel, priority, city, agent_id,
            resolution_hours, text
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    run_insert_test(
        "fk_unknown_subscriber",
        ticket_sql,
        (
            "TEST_TICKET_FK", "S9999", "2026-12-04",
            "billing", "call", "Low", "Test City",
            valid_agent, 1.0, "Constraint test"
        ),
        "FOREIGN KEY constraint failed"
    )

    # Test 6: Omit country and support_calls_30d.
    # The database should supply India and 0 automatically.
    defaults_sql = """
        INSERT INTO subscribers (
            subscriber_id, name, phone, city, plan_id, contract,
            tenure_months, monthly_charges_inr, autopay,
            signup_date, cancellation_reason,
            retention_offer_declined, churned
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    run_insert_test(
        "defaults",
        defaults_sql,
        (
            "TEST_DEFAULTS", "Default Test User",
            "TEST_PHONE_DEFAULTS", "Test City", "P01",
            "month-to-month", 12, 499.0, 0,
            "2026-01-01", None, 0, 0
        ),
        verify_defaults=True
    )

    # Save the six test results.
    tests_df = pd.DataFrame(test_results)
    tests_df.to_csv(
        OUTPUTS / "constraint_tests.csv", index=False
    )

    print("\nCONSTRAINT TEST RESULTS")
    print(tests_df.to_string(index=False))

    print("\nTEST CHECKS")
    for test_name, passed in test_outcomes:
        print(f"{test_name}: {'PASS' if passed else 'FAIL'}")

    print(
        "\nAll constraint checks passed:",
        all(passed for _, passed in test_outcomes)
    )

    # Confirm that rollback kept the original counts unchanged.
    print("\nCOUNTS AFTER CONSTRAINT TESTS")
    for table in table_names:
        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        print(table, count)

finally:
    con.close()

# Replace the existing database only after a successful build.
TEMP_DB_PATH.replace(DB_PATH)
print("\nExisting database safely replaced with the rebuilt database.")
