
"""Database integrity tests using a temporary SQLite database."""

import re
import sqlite3
import unittest
from pathlib import Path


class DatabaseValidationTests(unittest.TestCase):

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys = ON")

        schema_path = (
            Path(__file__).resolve().parents[1]
            / "database"
            / "schema.sql"
        )

        schema = schema_path.read_text()

        # Use the same MySQL-to-SQLite adaptation as existing tests.
        for name, body in re.findall(
            r"CREATE TABLE `(\w+)` \((.*?)\) ENGINE",
            schema,
            re.S,
        ):
            lines = []
            for line in body.splitlines():
                line = line.strip().rstrip(",")

                if not line or line.startswith(
                    ("KEY ", "UNIQUE KEY ")
                ):
                    continue

                line = re.sub(r"COLLATE \w+", "", line)
                line = line.replace("AUTO_INCREMENT", "")
                line = line.replace(
                    "ON UPDATE CURRENT_TIMESTAMP", ""
                )
                line = re.sub(r"\bint\b", "INTEGER", line)
                lines.append(line)

            self.conn.execute(
                f'CREATE TABLE "{name}" ({", ".join(lines)})'
            )

        self.conn.execute(
            "INSERT INTO QuestionnaireTemplate "
            "(template_id, template_name) "
            "VALUES (1, 'Supplier Risk Assessment')"
        )
        self.conn.execute(
            "INSERT INTO ThirdParty "
            "(third_party_id, name) "
            "VALUES (1, 'Test Supplier')"
        )
        self.conn.execute(
            "INSERT INTO User (user_id, name, email, role) "
            "VALUES (1, 'Test Manager', "
            "'manager@example.test', 'Risk Manager')"
        )
        self.conn.commit()

    def test_rejects_nonexistent_third_party(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO QuestionnaireInstance "
                "(template_id, third_party_id) "
                "VALUES (1, 999)"
            )

    def test_rejects_nonexistent_template(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO QuestionnaireInstance "
                "(template_id, third_party_id) "
                "VALUES (999, 1)"
            )

    def test_rejects_nonexistent_assignee(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO QuestionnaireInstance "
                "(template_id, third_party_id, assigned_to) "
                "VALUES (1, 1, 999)"
            )

    def test_valid_assignment_persists(self):
        self.conn.execute(
            "INSERT INTO QuestionnaireInstance "
            "(template_id, third_party_id, assigned_to, status) "
            "VALUES (1, 1, 1, 'Assigned')"
        )
        self.conn.commit()

        result = self.conn.execute(
            "SELECT template_id, third_party_id, "
            "assigned_to, status "
            "FROM QuestionnaireInstance"
        ).fetchone()

        self.assertEqual(result, (1, 1, 1, "Assigned"))


if __name__ == "__main__":
    unittest.main()

