# filename: applied_physics_lab_equipment_clean.py
"""
Applied Physics Lab Equipment Tracking System
Python + PyQt5 + SQLite

Install:
    pip install PyQt5==5.12.3

Run:
    python applied_physics_lab_equipment_clean.py

Default login after first run:
    username: admin
    password: Admin@123
Change this password before using real data.
"""
import hashlib
import os
import secrets
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QDialog,
    QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "university_lab.db")

LAB_NAME = "Applied Physics Laboratory"
APP_LOGIN_USERNAME = "admin"
APP_LOGIN_PASSWORD = "Admin@123"  # Change after first launch.


@contextmanager
def db_session(commit=False):
    """Open a SQLite connection, optionally commit, and always close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn.cursor()
        if commit:
            conn.commit()
    finally:
        conn.close()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000
    ).hex()
    return salt, digest


def verify_password(password, salt, expected):
    _, actual = password_hash(password, salt)
    return secrets.compare_digest(actual, expected)


def initialize_database():
    """Create the SQLite tables, indexes, and default admin account."""
    statements = [
        """CREATE TABLE IF NOT EXISTS Equipment (
            equipment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_tag TEXT NOT NULL UNIQUE,
            equipment_name TEXT NOT NULL,
            category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Available'
                CHECK(status IN ('Available','Issued','Retired')),
            condition_note TEXT DEFAULT 'Good',
            purchase_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS IssueRecord (
            issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_id INTEGER NOT NULL,
            issued_to TEXT NOT NULL,
            issue_date TEXT NOT NULL,
            due_date TEXT,
            return_date TEXT,
            notes TEXT,
            FOREIGN KEY (equipment_id) REFERENCES Equipment(equipment_id)
        )""",
        """CREATE TABLE IF NOT EXISTS AppUser (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Admin'
                CHECK(role IN ('Admin','Staff','Viewer'))
        )""",
        "CREATE INDEX IF NOT EXISTS idx_equipment_name ON Equipment(equipment_name)",
        "CREATE INDEX IF NOT EXISTS idx_equipment_category ON Equipment(category)",
        "CREATE INDEX IF NOT EXISTS idx_equipment_status ON Equipment(status)",
        "CREATE INDEX IF NOT EXISTS idx_issue_dates ON IssueRecord(issue_date, due_date)",
    ]
    with db_session(commit=True) as cur:
        for statement in statements:
            cur.execute(statement)

        cur.execute("SELECT user_id FROM AppUser WHERE username=?", (APP_LOGIN_USERNAME,))
        if cur.fetchone() is None:
            salt, digest = password_hash(APP_LOGIN_PASSWORD)
            cur.execute(
                "INSERT INTO AppUser(username, salt, password_hash, role) VALUES(?,?,?,'Admin')",
                (APP_LOGIN_USERNAME, salt, digest),
            )


def authenticate(username, password):
    with db_session() as cur:
        cur.execute(
            "SELECT salt, password_hash, role FROM AppUser WHERE username=?",
            (username,),
        )
        row = cur.fetchone()
    valid = bool(row and verify_password(password, row["salt"], row["password_hash"]))
    return valid, (row["role"] if row else None)


def configure_table(table, headers, stretch_all=True):
    """Apply consistent read-only row-selection settings to a QTableWidget."""
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setAlternatingRowColors(True)
    header = table.horizontalHeader()
    if stretch_all:
        header.setSectionResizeMode(QHeaderView.Stretch)
    else:
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
    table.setColumnHidden(0, True)


def fill_table(table, rows):
    """Populate a QTableWidget from a list of row sequences."""
    table.setRowCount(len(rows))
    for r, row_data in enumerate(rows):
        for c, value in enumerate(row_data):
            table.setItem(r, c, QTableWidgetItem(str("" if value is None else value)))


class EquipmentDialog(QDialog):
    def __init__(self, parent=None, record=None):
        super().__init__(parent)
        self.setWindowTitle("Equipment record")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.asset = QLineEdit()
        self.name = QLineEdit()
        self.category = QLineEdit()
        self.status = QComboBox()
        self.status.addItems(["Available", "Issued", "Retired"])
        self.condition = QLineEdit("Good")
        self.purchase = QDateEdit()
        self.purchase.setCalendarPopup(True)
        self.purchase.setDisplayFormat("yyyy-MM-dd")
        self.purchase.setDate(date.today())
        self.purchase.setSpecialValueText("Not set")

        form.addRow("Asset tag *", self.asset)
        form.addRow("Equipment name *", self.name)
        form.addRow("Category *", self.category)
        form.addRow("Status", self.status)
        form.addRow("Condition", self.condition)
        form.addRow("Purchase date", self.purchase)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        save = QPushButton("Save")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        if record:
            self.asset.setText(record["asset_tag"])
            self.name.setText(record["equipment_name"])
            self.category.setText(record["category"])
            self.status.setCurrentText(record["status"])
            self.condition.setText(record["condition_note"] or "")
            if record["purchase_date"]:
                self.purchase.setDate(QDate.fromString(record["purchase_date"], "yyyy-MM-dd"))
            else:
                self.purchase.setDate(self.purchase.minimumDate())

    def values(self):
        asset = self.asset.text().strip()
        name = self.name.text().strip()
        category = self.category.text().strip()
        if not asset or not name or not category:
            raise ValueError("Asset tag, equipment name, and category are required.")
        purchase = (
            None
            if self.purchase.date() == self.purchase.minimumDate()
            else self.purchase.date().toString("yyyy-MM-dd")
        )
        return (asset, name, category, self.status.currentText(), self.condition.text().strip(), purchase)


class IssueDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Issue equipment")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.equipment = QComboBox()
        with db_session() as cur:
            cur.execute(
                "SELECT equipment_id, asset_tag, equipment_name "
                "FROM Equipment WHERE status='Available' ORDER BY asset_tag"
            )
            for row in cur.fetchall():
                self.equipment.addItem(
                    f"{row['asset_tag']} - {row['equipment_name']}", row["equipment_id"]
                )

        self.borrower_type = QComboBox()
        self.borrower_type.addItems(["Student", "Staff"])
        self.borrower_name = QLineEdit()
        self.borrower_id = QLineEdit()
        self.issue_date = QDateEdit(QDate.currentDate())
        self.issue_date.setCalendarPopup(True)
        self.issue_date.setDisplayFormat("yyyy-MM-dd")
        self.due_date = QDateEdit(QDate.currentDate().addDays(7))
        self.due_date.setCalendarPopup(True)
        self.due_date.setDisplayFormat("yyyy-MM-dd")
        self.notes = QLineEdit()
        self.notes.setPlaceholderText("Optional notes")

        form.addRow("Available equipment *", self.equipment)
        form.addRow("Borrower type *", self.borrower_type)
        form.addRow("Borrower name *", self.borrower_name)
        form.addRow("Student/Staff ID *", self.borrower_id)
        form.addRow("Issue date *", self.issue_date)
        form.addRow("Expected return date *", self.due_date)
        form.addRow("Notes", self.notes)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        save = QPushButton("Confirm issue")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

    def values(self):
        if self.equipment.currentData() is None:
            raise ValueError("There is no available equipment to issue.")
        name = self.borrower_name.text().strip()
        bid = self.borrower_id.text().strip()
        if not name or not bid:
            raise ValueError("Borrower name and ID are required.")
        issue = self.issue_date.date()
        due = self.due_date.date()
        if due < issue:
            raise ValueError("Expected return date cannot be earlier than issue date.")
        details = f"Borrower type: {self.borrower_type.currentText()}; Borrower ID: {bid}"
        note = self.notes.text().strip()
        if note:
            details += f"; Notes: {note}"
        return (
            self.equipment.currentData(), name,
            issue.toString("yyyy-MM-dd"), due.toString("yyyy-MM-dd"), details,
        )


class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Applied Physics Lab Equipment Tracking System")
        self.setFixedWidth(390)
        layout = QVBoxLayout(self)

        title = QLabel("APPLIED PHYSICS LAB")
        title.setObjectName("title")
        layout.addWidget(title)

        form = QFormLayout()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        layout.addLayout(form)

        btn = QPushButton("Sign in")
        btn.clicked.connect(self.login)
        layout.addWidget(btn)
        self.role = None

    def login(self):
        try:
            ok, role = authenticate(self.username.text().strip(), self.password.text())
            if ok:
                self.role = role
                self.accept()
            else:
                QMessageBox.warning(self, "Login failed", "Invalid username or password.")
        except sqlite3.Error as exc:
            QMessageBox.critical(self, "Database error", str(exc))


class MainWindow(QMainWindow):
    def __init__(self, role):
        super().__init__()
        self.role = role
        self.setWindowTitle("Applied Physics Lab Equipment Tracking System")
        self.resize(1180, 740)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        side = QVBoxLayout(sidebar)
        brand = QLabel("PHYSICS LAB TRACKER")
        brand.setObjectName("brand")
        side.addWidget(brand)

        for label, handler in [
            ("Dashboard", self.show_dashboard),
            ("Equipment", self.show_equipment),
            ("Issue / Return", self.show_issues),
            ("Records / History", self.show_records),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(handler)
            side.addWidget(btn)

        side.addStretch()
        side.addWidget(QLabel(f"Signed in as: {role}"))
        outer.addWidget(sidebar)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        self.dashboard = self.make_dashboard()
        self.equipment_page = self.make_equipment_page()
        self.issues_page = self.make_issues_page()
        self.records_page = self.make_records_page()
        for page in (self.dashboard, self.equipment_page, self.issues_page, self.records_page):
            self.stack.addWidget(page)

        self.show_dashboard()
        self.refresh_equipment()

    def make_page_header(self, layout, heading, subtitle=None):
        title = QLabel(heading)
        title.setObjectName("title")
        layout.addWidget(title)
        if subtitle:
            layout.addWidget(QLabel(subtitle))

    def make_dashboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.make_page_header(
            layout, "Dashboard",
            f"Overview for {LAB_NAME}. Use Equipment to register, search, edit, and remove records."
        )
        self.stats_label = QLabel("Loading statistics…")
        self.stats_label.setObjectName("stat")
        layout.addWidget(self.stats_label)
        layout.addStretch()
        return page

    def make_equipment_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.make_page_header(layout, "Equipment")

        search_row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search asset tag, name, category, status, or condition…")
        self.search.returnPressed.connect(self.refresh_equipment)
        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self.refresh_equipment)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear_search)
        search_row.addWidget(self.search, 1)
        search_row.addWidget(search_btn)
        search_row.addWidget(clear_btn)
        layout.addLayout(search_row)

        actions = QHBoxLayout()
        for label, handler in [
            ("Add equipment", self.add_equipment),
            ("Edit selected", self.edit_equipment),
            ("Delete selected", self.delete_equipment),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(handler)
            actions.addWidget(btn)
        actions.addStretch()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_equipment)
        actions.addWidget(refresh_btn)
        layout.addLayout(actions)

        self.table = QTableWidget(0, 6)
        configure_table(self.table, ["ID", "Asset tag", "Equipment", "Category", "Status", "Condition"])
        layout.addWidget(self.table, 1)
        self.result_label = QLabel("")
        layout.addWidget(self.result_label)
        return page

    def make_issues_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.make_page_header(
            layout, "Issue and Return Management",
            "Track equipment issued to students and staff, including expected and actual return dates."
        )

        actions = QHBoxLayout()
        issue_btn = QPushButton("Issue equipment")
        issue_btn.clicked.connect(self.issue_equipment)
        return_btn = QPushButton("Record return")
        return_btn.clicked.connect(self.return_equipment)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_issues)
        actions.addWidget(issue_btn)
        actions.addWidget(return_btn)
        actions.addStretch()
        actions.addWidget(refresh_btn)
        layout.addLayout(actions)

        self.issue_table = QTableWidget(0, 8)
        configure_table(
            self.issue_table,
            ["Issue ID", "Asset tag", "Equipment", "Issued to", "Borrower details", "Issue date", "Due date", "Status"],
        )
        layout.addWidget(self.issue_table, 1)
        self.issue_result_label = QLabel("")
        layout.addWidget(self.issue_result_label)
        return page

    def make_records_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.make_page_header(
            layout, "Records / History",
            "Review registered equipment and complete issue and return history."
        )

        controls = QHBoxLayout()
        self.record_type = QComboBox()
        self.record_type.addItems(["Equipment Records", "Issue & Return History"])
        self.record_type.currentIndexChanged.connect(self.refresh_records)
        self.record_search = QLineEdit()
        self.record_search.setPlaceholderText("Search the selected record list...")
        self.record_search.returnPressed.connect(self.refresh_records)
        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self.refresh_records)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear_record_search)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_records)
        controls.addWidget(self.record_type, 1)
        controls.addWidget(self.record_search, 2)
        controls.addWidget(search_btn)
        controls.addWidget(clear_btn)
        controls.addWidget(refresh_btn)
        layout.addLayout(controls)

        self.records_table = QTableWidget(0, 1)
        configure_table(self.records_table, ["ID"], stretch_all=False)
        layout.addWidget(self.records_table, 1)
        self.records_result_label = QLabel("")
        layout.addWidget(self.records_result_label)
        return page

    def show_dashboard(self):
        self.stack.setCurrentWidget(self.dashboard)
        self.refresh_stats()

    def show_equipment(self):
        self.stack.setCurrentWidget(self.equipment_page)
        self.refresh_equipment()

    def show_issues(self):
        self.stack.setCurrentWidget(self.issues_page)
        self.refresh_issues()

    def show_records(self):
        self.stack.setCurrentWidget(self.records_page)
        self.refresh_records()

    def refresh_all(self):
        self.refresh_issues()
        self.refresh_equipment()
        self.refresh_stats()

    def refresh_stats(self):
        with db_session() as cur:
            cur.execute("SELECT COUNT(*) FROM Equipment")
            total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM Equipment WHERE status='Available'")
            available = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM Equipment WHERE status='Issued'")
            issued = cur.fetchone()[0]
        self.stats_label.setText(
            f"Total equipment: {total:,}\n\nAvailable: {available:,}    Issued: {issued:,}"
        )

    def refresh_equipment(self):
        term = self.search.text().strip()
        query = """
            SELECT equipment_id, asset_tag, equipment_name, category, status,
                   COALESCE(condition_note, '')
            FROM Equipment
        """
        params = ()
        if term:
            like = f"%{term}%"
            query += (
                " WHERE asset_tag LIKE ? OR equipment_name LIKE ? OR category LIKE ?"
                " OR status LIKE ? OR condition_note LIKE ?"
            )
            params = (like,) * 5
        query += " ORDER BY equipment_id DESC LIMIT 3000"

        with db_session() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        fill_table(self.table, rows)
        self.result_label.setText(f"{len(rows)} record(s) shown")

    def refresh_issues(self):
        with db_session() as cur:
            cur.execute("""
                SELECT ir.issue_id, e.asset_tag, e.equipment_name, ir.issued_to,
                       COALESCE(ir.notes, ''), ir.issue_date, COALESCE(ir.due_date, '')
                FROM IssueRecord ir
                JOIN Equipment e ON e.equipment_id = ir.equipment_id
                WHERE ir.return_date IS NULL
                ORDER BY ir.due_date, ir.issue_id DESC
            """)
            rows = cur.fetchall()

        today = date.today().isoformat()
        data = [
            (*r, "Overdue" if r[6] and r[6] < today else "Issued")
            for r in rows
        ]
        fill_table(self.issue_table, data)
        self.issue_result_label.setText(
            f"{len(data)} active issue(s). Select a row to record a return."
        )

    def refresh_records(self):
        record_type = self.record_type.currentText()
        term = self.record_search.text().strip()
        like = f"%{term}%"
        params = ()

        if record_type == "Equipment Records":
            headers = [
                "ID", "Asset Tag", "Equipment Name", "Category",
                "Status", "Condition", "Purchase Date",
            ]
            query = """
                SELECT equipment_id, asset_tag, equipment_name, category,
                       status, COALESCE(condition_note, ''), COALESCE(purchase_date, '')
                FROM Equipment
            """
            if term:
                query += (
                    " WHERE asset_tag LIKE ? OR equipment_name LIKE ? OR category LIKE ?"
                    " OR status LIKE ? OR condition_note LIKE ? OR purchase_date LIKE ?"
                )
                params = (like,) * 6
            query += " ORDER BY equipment_id DESC LIMIT 5000"
            with db_session() as cur:
                cur.execute(query, params)
                data = cur.fetchall()
        else:
            headers = [
                "Issue ID", "Asset Tag", "Equipment Name", "Borrower's Name",
                "Issue Date", "Due Date", "Return Date", "Status", "Notes",
            ]
            query = """
                SELECT ir.issue_id, e.asset_tag, e.equipment_name, ir.issued_to,
                       ir.issue_date, COALESCE(ir.due_date, ''),
                       COALESCE(ir.return_date, ''), COALESCE(ir.notes, '')
                FROM IssueRecord ir
                JOIN Equipment e ON e.equipment_id = ir.equipment_id
            """
            if term:
                query += (
                    " WHERE e.asset_tag LIKE ? OR e.equipment_name LIKE ?"
                    " OR ir.issued_to LIKE ? OR ir.issue_date LIKE ?"
                    " OR ir.due_date LIKE ? OR ir.return_date LIKE ? OR ir.notes LIKE ?"
                )
                params = (like,) * 7
            query += " ORDER BY ir.issue_id DESC LIMIT 5000"
            with db_session() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
            data = [
                (r[0], r[1], r[2], r[3], r[4], r[5], r[6],
                 "Returned" if r[6] else "Currently Issued", r[7])
                for r in rows
            ]

        self.records_table.clear()
        configure_table(self.records_table, headers, stretch_all=False)
        fill_table(self.records_table, data)
        self.records_table.resizeColumnsToContents()
        self.records_result_label.setText(f"{len(data)} record(s) shown in {record_type}.")

    def selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select equipment", "Select a row first.")
            return None
        return int(self.table.item(row, 0).text())

    def add_equipment(self):
        dialog = EquipmentDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            with db_session(commit=True) as cur:
                cur.execute(
                    "INSERT INTO Equipment"
                    "(asset_tag, equipment_name, category, status, condition_note, purchase_date) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    dialog.values(),
                )
            self.refresh_equipment()
            self.refresh_stats()
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not save", str(exc))

    def edit_equipment(self):
        equipment_id = self.selected_id()
        if equipment_id is None:
            return
        with db_session() as cur:
            cur.execute("SELECT * FROM Equipment WHERE equipment_id=?", (equipment_id,))
            record = cur.fetchone()
        if not record:
            QMessageBox.warning(self, "Not found", "That equipment record no longer exists.")
            return
        dialog = EquipmentDialog(self, record)
        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            with db_session(commit=True) as cur:
                cur.execute(
                    "UPDATE Equipment SET asset_tag=?, equipment_name=?, category=?, "
                    "status=?, condition_note=?, purchase_date=? WHERE equipment_id=?",
                    dialog.values() + (equipment_id,),
                )
            self.refresh_equipment()
            self.refresh_stats()
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not update", str(exc))

    def delete_equipment(self):
        equipment_id = self.selected_id()
        if equipment_id is None:
            return
        answer = QMessageBox.question(
            self, "Confirm deletion", "Delete this equipment record?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        try:
            with db_session(commit=True) as cur:
                cur.execute("DELETE FROM Equipment WHERE equipment_id=?", (equipment_id,))
        except sqlite3.Error as exc:
            QMessageBox.warning(
                self, "Cannot delete",
                "This equipment may have issue history. "
                f"Keep the history and mark it Retired instead.\n\n{exc}",
            )
        self.refresh_equipment()
        self.refresh_stats()

    def issue_equipment(self):
        dialog = IssueDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            equipment_id, issued_to, issue_date, due_date, notes = dialog.values()
            with db_session(commit=True) as cur:
                cur.execute("SELECT status FROM Equipment WHERE equipment_id=?", (equipment_id,))
                equipment = cur.fetchone()
                if equipment is None or equipment["status"] != "Available":
                    raise ValueError("This equipment is no longer available. Refresh and try again.")
                cur.execute(
                    "INSERT INTO IssueRecord(equipment_id, issued_to, issue_date, due_date, notes) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (equipment_id, issued_to, issue_date, due_date, notes),
                )
                cur.execute("UPDATE Equipment SET status='Issued' WHERE equipment_id=?", (equipment_id,))
            self.refresh_all()
            QMessageBox.information(self, "Equipment issued", "The equipment has been issued successfully.")
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not issue equipment", str(exc))

    def return_equipment(self):
        row = self.issue_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an issue", "Select an active issue record first.")
            return
        issue_id = int(self.issue_table.item(row, 0).text())
        answer = QMessageBox.question(
            self, "Confirm return",
            "Record this equipment as returned today and make it available again?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        try:
            with db_session(commit=True) as cur:
                cur.execute(
                    "SELECT equipment_id FROM IssueRecord WHERE issue_id=? AND return_date IS NULL",
                    (issue_id,),
                )
                rec = cur.fetchone()
                if rec is None:
                    QMessageBox.warning(self, "Already returned", "This issue record is no longer active.")
                    return
                cur.execute(
                    "UPDATE IssueRecord SET return_date=? WHERE issue_id=?",
                    (date.today().isoformat(), issue_id),
                )
                cur.execute(
                    "UPDATE Equipment SET status='Available' WHERE equipment_id=?",
                    (rec["equipment_id"],),
                )
        except sqlite3.Error as exc:
            QMessageBox.critical(self, "Database error", str(exc))
            return
        self.refresh_all()
        QMessageBox.information(self, "Return recorded", "The equipment is now marked as Available.")

    def clear_search(self):
        self.search.clear()
        self.refresh_equipment()

    def clear_record_search(self):
        self.record_search.clear()
        self.refresh_records()


def apply_theme(app):
    app.setStyleSheet("""
        QWidget, QDialog, QMessageBox { background: #080808; color: #D4AF37; font-size: 13px; }
        QFrame#sidebar { background: #101010; min-width: 205px; border-right: 1px solid #70591E; }
        QLabel#brand { color: #E0B83F; font-size: 18px; font-weight: bold; padding: 14px 8px; }
        QLabel#title { color: #E0B83F; font-size: 24px; font-weight: bold; padding: 8px 0; }
        QLabel#stat {
            background: #101010; color: #E0B83F; border: 1px solid #70591E;
            border-radius: 10px; padding: 24px; font-size: 18px;
        }
        QPushButton {
            background: #29220F; color: #D4AF37; border: 1px solid #70591E;
            border-radius: 6px; padding: 10px 14px;
        }
        QPushButton:hover { background: #403316; color: #E0B83F; }
        QPushButton:pressed { background: #19170F; color: #E0B83F; }
        QLineEdit, QComboBox, QDateEdit {
            background: #101010; color: #D4AF37; border: 1px solid #70591E;
            border-radius: 5px; padding: 8px;
            selection-background-color: #403316; selection-color: #E0B83F;
        }
        QComboBox QAbstractItemView, QCalendarWidget QWidget, QCalendarWidget QAbstractItemView {
            background: #101010; color: #D4AF37;
            selection-background-color: #403316; selection-color: #E0B83F;
        }
        QTableWidget {
            background: #101010; color: #D4AF37; alternate-background-color: #19170F;
            gridline-color: #70591E; border: 1px solid #70591E;
            selection-background-color: #403316; selection-color: #E0B83F;
        }
        QHeaderView::section {
            background: #19170F; color: #E0B83F; padding: 8px;
            border: 1px solid #70591E; font-weight: bold;
        }
        QScrollBar:vertical, QScrollBar:horizontal {
            background: #101010; border: 1px solid #70591E; width: 12px; height: 12px;
        }
        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
            background: #29220F; border-radius: 5px; min-height: 20px;
        }
        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: #403316; }
    """)


def main():
    try:
        initialize_database()
        app = QApplication(sys.argv)
        apply_theme(app)
        login = LoginDialog()
        if login.exec_() != QDialog.Accepted:
            return
        window = MainWindow(login.role)
        window.show()
        sys.exit(app.exec_())
    except sqlite3.Error as exc:
        print("SQLite database setup failed:", exc)
        print("Check that this folder is writable and Python includes sqlite3.")
        sys.exit(1)


if __name__ == "__main__":
    main()
