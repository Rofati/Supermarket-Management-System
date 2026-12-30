from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCalendarWidget,
    QDateEdit,
    QDoubleSpinBox,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QWidget,
    QAbstractSpinBox,
)

from api_client import APIError, api_client
from async_helpers import RequestGuard, handle_api_error
from formatters import extract_results
from notifications import Notification
from ui_widgets import (
    AnimatedComboBox,
    DebouncedSearchBar,
    EmptyStateOverlay,
    FormDialog,
    create_table,
    get_selected_row_data,
    make_table_item,
    set_table_rows,
)


EMPLOYEES_ENDPOINT = "/api/employees/"

ROLE_CHOICES = [
    ("ADMIN", "Administrator"),
    ("MANAGER", "Manager"),
    ("CASHIER", "Cashier"),
    ("INVENTORY", "Inventory Clerk"),
    ("ACCOUNTANT", "Accountant"),
]

STATUS_CHOICES = [
    ("ACTIVE", "Active"),
    ("INACTIVE", "Inactive"),
    ("SUSPENDED", "Suspended"),
    ("TERMINATED", "Terminated"),
]

LEFT_ALIGN = (
    Qt.AlignmentFlag.AlignVCenter
    | Qt.AlignmentFlag.AlignLeft
)

CENTER_ALIGN = (
    Qt.AlignmentFlag.AlignVCenter
    | Qt.AlignmentFlag.AlignCenter
)


def _role_label(value):
    return dict(ROLE_CHOICES).get(value, value or "-")


def _status_label(value):
    return dict(STATUS_CHOICES).get(value, value or "-")


# ============================================================
# MODERN HIRE DATE CALENDAR
# ============================================================

def configure_hire_date_calendar(date_input):
    today = QDate.currentDate()

    date_input.setMinimumDate(QDate(1900, 1, 1))
    date_input.setMaximumDate(today)
    date_input.setCalendarPopup(True)
    date_input.setDisplayFormat("dd MMM yyyy")
    date_input.setDate(today)

    date_input.setMinimumHeight(44)
    date_input.setMinimumWidth(170)

    date_input.setStyleSheet("""
        QDateEdit {
            background-color: #FFFFFF;
            color: #172033;
            border: 1px solid #CBD5E1;
            border-radius: 9px;
            padding: 9px 12px;
            font-size: 13px;
            font-weight: 500;
            selection-background-color: #2563EB;
            selection-color: #FFFFFF;
        }

        QDateEdit:hover {
            border: 1px solid #60A5FA;
            background-color: #F8FAFF;
        }

        QDateEdit:focus {
            border: 1px solid #2563EB;
            background-color: #FFFFFF;
        }

        QDateEdit::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 38px;
            border: none;
            border-left: 1px solid #E2E8F0;
            border-top-right-radius: 9px;
            border-bottom-right-radius: 9px;
            background-color: #F8FAFC;
        }

        QDateEdit::drop-down:hover {
            background-color: #DBEAFE;
        }
    """)

    calendar = date_input.calendarWidget()

    calendar.setObjectName("hireDateCalendar")
    calendar.setMinimumWidth(320)
    calendar.setMinimumHeight(250)

    calendar.setNavigationBarVisible(True)
    calendar.setGridVisible(True)

    calendar.setFirstDayOfWeek(
        Qt.DayOfWeek.Monday
    )

    calendar.setHorizontalHeaderFormat(
        QCalendarWidget.HorizontalHeaderFormat.ShortDayNames
    )

    calendar.setVerticalHeaderFormat(
        QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
    )

    calendar.setMinimumDate(QDate(1900, 1, 1))
    calendar.setMaximumDate(today)

    calendar.setStyleSheet("""
        QCalendarWidget {
            background-color: #FFFFFF;
            color: #172033;
            border: 1px solid #CBD5E1;
        }

        QCalendarWidget QToolButton {
            background-color: #2563EB;
            color: #FFFFFF;
            border: none;
            border-radius: 4px;
            padding: 7px;
            margin: 3px;
            font-size: 12px;
            font-weight: 600;
        }

        QCalendarWidget QToolButton:hover {
            background-color: #1D4ED8;
        }

        QCalendarWidget QToolButton:pressed {
            background-color: #1E40AF;
        }

        QCalendarWidget QToolButton::menu-indicator {
            image: none;
        }

        QCalendarWidget QSpinBox {
            background-color: #2563EB;
            color: #FFFFFF;
            border: none;
            padding: 4px;
            selection-background-color: #1D4ED8;
            selection-color: #FFFFFF;
        }

        QCalendarWidget QMenu {
            background-color: #FFFFFF;
            color: #172033;
        }

        QCalendarWidget QAbstractItemView {
            background-color: #FFFFFF;
            color: #172033;
            selection-background-color: #2563EB;
            selection-color: #FFFFFF;
            alternate-background-color: #FFFFFF;
            outline: none;
            font-size: 12px;
            gridline-color: #CBD5E1;
        }

        QCalendarWidget QTableView {
            background-color: #FFFFFF;
            color: #172033;
            gridline-color: #CBD5E1;
            selection-background-color: #2563EB;
            selection-color: #FFFFFF;
            alternate-background-color: #FFFFFF;
            outline: none;
            font-size: 12px;
        }

        QCalendarWidget QHeaderView::section {
            background-color: #E2E8F0;
            color: #172033;
            border: 1px solid #CBD5E1;
            padding: 6px;
            font-size: 11px;
            font-weight: 700;
        }
    """)

    today_format = QTextCharFormat()

    today_format.setBackground(
        QColor("#DBEAFE")
    )

    today_format.setForeground(
        QColor("#1D4ED8")
    )

    today_format.setFontWeight(700)

    calendar.setDateTextFormat(
        today,
        today_format,
    )

    date_input.setToolTip(
        "Select the employee's actual hiring date. "
        "Future dates are not allowed."
    )

    return calendar


# ============================================================
# MODERN BASIC SALARY FIELD
# ============================================================

def configure_salary_input(salary_input):
    salary_input.setDecimals(2)
    salary_input.setMinimum(0)
    salary_input.setMaximum(999999999.99)
    salary_input.setPrefix("KSh ")
    salary_input.setMinimumHeight(44)
    salary_input.setSingleStep(100)
    salary_input.setAccelerated(True)
    salary_input.setGroupSeparatorShown(True)

    salary_input.setButtonSymbols(
        QAbstractSpinBox.ButtonSymbols.UpDownArrows
    )

    salary_input.setAlignment(
        Qt.AlignmentFlag.AlignLeft
    )

    salary_input.setStyleSheet("""
        QDoubleSpinBox {
            background-color: #FFFFFF;
            color: #172033;
            border: 1px solid #CBD5E1;
            border-radius: 9px;
            padding: 8px 42px 8px 12px;
            font-size: 13px;
            font-weight: 600;
            selection-background-color: #2563EB;
            selection-color: #FFFFFF;
        }

        QDoubleSpinBox:hover {
            border: 1px solid #60A5FA;
            background-color: #F8FAFF;
        }

        QDoubleSpinBox:focus {
            border: 1px solid #2563EB;
            background-color: #FFFFFF;
        }

        QDoubleSpinBox::up-button {
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 32px;
            height: 21px;
            border: none;
            border-left: 1px solid #E2E8F0;
            border-top-right-radius: 8px;
            background-color: #F8FAFC;
        }

        QDoubleSpinBox::down-button {
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 32px;
            height: 21px;
            border: none;
            border-left: 1px solid #E2E8F0;
            border-bottom-right-radius: 8px;
            background-color: #F8FAFC;
        }

        QDoubleSpinBox::up-button:hover,
        QDoubleSpinBox::down-button:hover {
            background-color: #DBEAFE;
        }
    """)

    salary_input.setToolTip(
        "Enter the employee's basic monthly salary in Kenyan Shillings."
    )


# ============================================================
# EMPLOYEE REGISTRATION / EDIT FORM
# ============================================================

class EmployeeForm(FormDialog):

    def __init__(
        self,
        employee=None,
        is_admin=False,
        parent=None,
    ):
        self.employee = employee
        self.is_admin = is_admin

        super().__init__(
            title=(
                "Edit Employee"
                if employee
                else "Register Employee"
            ),
            parent=parent,
            submit_text="Save Employee",
            busy_text="Saving...",
            width=520,
        )

        self.build_fields()

        if employee:
            self.load_employee()
        else:
            self.load_next_employee_number()

    def build_fields(self):
        self.employee_number_input = QLineEdit()
        self.employee_number_input.setReadOnly(True)

        self.employee_number_input.setPlaceholderText(
            "Loading employee number..."
        )

        self.employee_number_input.setToolTip(
            "Employee numbers are automatically generated by the system."
        )

        self.first_name_input = QLineEdit()
        self.first_name_input.setPlaceholderText("First name")

        self.last_name_input = QLineEdit()
        self.last_name_input.setPlaceholderText("Last name")

        self.other_names_input = QLineEdit()
        self.other_names_input.setPlaceholderText(
            "Other names (optional)"
        )

        self.phone_input = QLineEdit()
        self.phone_input.setPlaceholderText("Phone number")

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Email address")

        self.national_id_input = QLineEdit()
        self.national_id_input.setPlaceholderText(
            "National ID (optional)"
        )

        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText(
            "Physical address (optional)"
        )

        self.job_title_input = QLineEdit()
        self.job_title_input.setPlaceholderText(
            "e.g. Store Manager"
        )

        # SYSTEM ROLE
        self.role_input = AnimatedComboBox()

        for value, label in ROLE_CHOICES:
            if value == "ADMIN" and not self.is_admin:
                continue

            self.role_input.addItem(label, value)

        # HIRE DATE
        self.date_hired_input = QDateEdit()

        configure_hire_date_calendar(
            self.date_hired_input
        )

        # BASIC SALARY
        self.salary_input = QDoubleSpinBox()

        configure_salary_input(
            self.salary_input
        )

        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText(
            "Additional notes (optional)"
        )

        self.add_field(
            "Employee Number:",
            self.employee_number_input,
        )

        self.add_field(
            "First Name:",
            self.first_name_input,
        )

        self.add_field(
            "Last Name:",
            self.last_name_input,
        )

        self.add_field(
            "Other Names:",
            self.other_names_input,
        )

        self.add_field(
            "Phone:",
            self.phone_input,
        )

        self.add_field(
            "Email:",
            self.email_input,
        )

        self.add_field(
            "National ID:",
            self.national_id_input,
        )

        self.add_field(
            "Address:",
            self.address_input,
        )

        self.add_field(
            "Job Title:",
            self.job_title_input,
        )

        self.add_field(
            "System Role:",
            self.role_input,
        )

        self.add_field(
            "Date Hired:",
            self.date_hired_input,
        )

        self.add_field(
            "Basic Salary:",
            self.salary_input,
        )

        self.add_field(
            "Notes:",
            self.notes_input,
        )

        if not self.is_admin:
            self.role_input.setToolTip(
                "Only an administrator can assign the Administrator role."
            )

        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setDefault(False)

    # AUTOMATIC EMPLOYEE NUMBER PREVIEW

    def load_next_employee_number(self):
        self.employee_number_input.setText("Loading...")

        self.employee_number_input.setPlaceholderText(
            "Requesting next employee number..."
        )

        self.employee_number_input.setToolTip(
            "Retrieving the next available employee number from the server."
        )

        api_client.get(
            f"{EMPLOYEES_ENDPOINT}next-number/",
            timeout=20,
            owner=self,
            on_success=self._on_employee_number_loaded,
            on_error=self._on_employee_number_error,
        )

    def _on_employee_number_loaded(self, data):
        if not isinstance(data, dict):
            self._on_employee_number_error(
                APIError(
                    "Invalid employee number response."
                )
            )
            return

        employee_number = data.get("employee_number")

        if not employee_number:
            self._on_employee_number_error(
                APIError(
                    "The server did not return an employee number."
                )
            )
            return

        self.employee_number_input.setText(
            str(employee_number)
        )

        self.employee_number_input.setPlaceholderText("")

        self.employee_number_input.setToolTip(
            "Preview of the next employee number. "
            "The server confirms the final number when saving."
        )

    def _on_employee_number_error(self, err):
        self.employee_number_input.clear()

        self.employee_number_input.setPlaceholderText(
            "Could not retrieve number"
        )

        self.employee_number_input.setToolTip(
            "The employee number will still be generated by the "
            "server when you save this employee."
        )

        handle_api_error(
            self,
            "Employee Number",
            err,
        )

    # LOAD EXISTING EMPLOYEE

    def load_employee(self):
        employee = self.employee

        self.employee_number_input.setText(
            employee.get("employee_number", "")
        )

        self.first_name_input.setText(
            employee.get("first_name", "")
        )

        self.last_name_input.setText(
            employee.get("last_name", "")
        )

        self.other_names_input.setText(
            employee.get("other_names", "")
        )

        self.phone_input.setText(
            employee.get("phone", "")
        )

        self.email_input.setText(
            employee.get("email", "")
        )

        self.national_id_input.setText(
            employee.get("national_id", "")
        )

        self.address_input.setText(
            employee.get("address", "")
        )

        self.job_title_input.setText(
            employee.get("job_title", "")
        )

        date_hired = employee.get("date_hired")

        if date_hired:
            selected_date = QDate.fromString(
                str(date_hired),
                Qt.DateFormat.ISODate,
            )

            if selected_date.isValid():
                if selected_date > QDate.currentDate():
                    selected_date = QDate.currentDate()

                self.date_hired_input.setDate(
                    selected_date
                )
            else:
                self.date_hired_input.setDate(
                    QDate.currentDate()
                )
        else:
            self.date_hired_input.setDate(
                QDate.currentDate()
            )

        self.salary_input.setValue(
            float(employee.get("basic_salary") or 0)
        )

        self.notes_input.setText(
            employee.get("notes", "")
        )

        role = employee.get("role", "CASHIER")
        index = self.role_input.findData(role)

        if index >= 0:
            self.role_input.setCurrentIndex(index)

    # SAVE EMPLOYEE

    def on_submit(self):
        first_name = self.first_name_input.text().strip()
        last_name = self.last_name_input.text().strip()

        if not first_name or not last_name:
            Notification.warning(
                self,
                "Validation",
                "First name and last name are required.",
            )
            return

        selected_date = self.date_hired_input.date()

        if selected_date > QDate.currentDate():
            Notification.warning(
                self,
                "Invalid Hiring Date",
                "The hiring date cannot be in the future.",
            )
            return

        date_hired = selected_date.toString(
            Qt.DateFormat.ISODate
        )

        payload = {
            "first_name": first_name,
            "last_name": last_name,
            "other_names": self.other_names_input.text().strip(),
            "phone": self.phone_input.text().strip(),
            "email": self.email_input.text().strip(),
            "national_id": self.national_id_input.text().strip(),
            "address": self.address_input.text().strip(),
            "job_title": self.job_title_input.text().strip(),
            "role": self.role_input.currentData(),
            "date_hired": date_hired,
            "basic_salary": str(self.salary_input.value()),
            "notes": self.notes_input.text().strip(),
        }

        if not self.start_saving():
            return

        if self.employee:
            url = (
                f"{EMPLOYEES_ENDPOINT}"
                f"{self.employee['id']}/"
            )
            request_fn = api_client.patch
        else:
            url = EMPLOYEES_ENDPOINT
            request_fn = api_client.post

        request_fn(
            url,
            json=payload,
            timeout=20,
            owner=self,
            on_success=self._on_save_success,
            on_error=self._on_save_error,
            on_finished=self.finish_saving,
        )

    def _on_save_success(self, data):
        employee_number = data.get(
            "employee_number",
            "",
        )

        Notification.success(
            self,
            (
                f"Employee {employee_number} saved successfully."
                if employee_number
                else "Employee information saved successfully."
            ),
            title="Success",
        )

        self.accept()

    def _on_save_error(self, err):
        self.handle_save_error(
            err,
            title="Employee Save Failed",
        )


# ============================================================
# CREATE EMPLOYEE LOGIN ACCOUNT
# ============================================================

class CreateEmployeeAccountForm(FormDialog):

    def __init__(self, employee, parent=None):
        self.employee = employee

        super().__init__(
            title="Create Employee Login",
            parent=parent,
            submit_text="Create Login Account",
            busy_text="Creating Account...",
            width=440,
        )

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText(
            "Choose a username"
        )

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText(
            "Enter a strong password"
        )

        self.password_input.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setPlaceholderText(
            "Confirm password"
        )

        self.confirm_password_input.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        self.add_field(
            "Employee:",
            QLabel(employee.get("full_name", "")),
        )

        self.add_field(
            "Username:",
            self.username_input,
        )

        self.add_field(
            "Password:",
            self.password_input,
        )

        self.add_field(
            "Confirm Password:",
            self.confirm_password_input,
        )

        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setDefault(False)

    def on_submit(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        confirmation = self.confirm_password_input.text()

        if not username:
            Notification.warning(
                self,
                "Validation",
                "Username is required.",
            )
            self.username_input.setFocus()
            return

        if not password:
            Notification.warning(
                self,
                "Validation",
                "Password is required.",
            )
            self.password_input.setFocus()
            return

        if password != confirmation:
            Notification.warning(
                self,
                "Validation",
                "The passwords do not match.",
            )

            self.confirm_password_input.clear()
            self.confirm_password_input.setFocus()
            return

        if not self.start_saving():
            return

        url = (
            f"{EMPLOYEES_ENDPOINT}"
            f"{self.employee['id']}/create-account/"
        )

        api_client.post(
            url,
            json={
                "username": username,
                "password": password,
            },
            timeout=20,
            owner=self,
            on_success=self._on_success,
            on_error=self._on_error,
            on_finished=self.finish_saving,
        )

    def _on_success(self, _data):
        Notification.success(
            self,
            "Login account created successfully.",
            title="Success",
        )

        self.accept()

    def _on_error(self, err):
        self.handle_save_error(
            err,
            title="Account Creation Failed",
        )


# ============================================================
# EMPLOYEES MANAGEMENT PAGE
# ============================================================

class EmployeesPage(QWidget):

    def __init__(
        self,
        token=None,
        username="User",
        user_data=None,
        parent=None,
    ):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.user_data = user_data or {}

        self.employees = []

        self._load_guard = RequestGuard()

        self.is_admin = api_client.role == "admin"

        self.can_manage = api_client.role in (
            "admin",
            "manager",
        )

        self.setObjectName("pageRoot")

        self.build_interface()
        self.load_employees()

    # TOOLBAR BUTTON

    def _create_toolbar_button(
        self,
        text,
        slot,
        object_name=None,
    ):
        button = QPushButton(text)

        if object_name:
            button.setObjectName(object_name)

        button.setMinimumHeight(40)
        button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        button.clicked.connect(slot)

        return button

    # BUILD INTERFACE

    def build_interface(self):
        main_layout = QVBoxLayout(self)

        main_layout.setContentsMargins(
            0, 10, 0, 0
        )

        main_layout.setSpacing(14)

        # TOOLBAR

        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")

        toolbar_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        toolbar_card.setStyleSheet("""
            QFrame#toolbarCard {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
            }

            QFrame#toolbarCard QLabel {
                background-color: transparent;
                border: none;
            }
        """)

        toolbar = QHBoxLayout(toolbar_card)

        toolbar.setContentsMargins(
            14, 12, 14, 12
        )

        toolbar.setSpacing(8)

        self.search_input = DebouncedSearchBar(
            placeholder=(
                "Search by employee name, number or phone..."
            ),
            delay_ms=300,
        )

        self.search_input.setMinimumHeight(40)

        self.search_input.search_triggered.connect(
            self.load_employees
        )

        self.role_filter = AnimatedComboBox()

        self.role_filter.addItem(
            "All Roles",
            "",
        )

        for value, label in ROLE_CHOICES:
            self.role_filter.addItem(
                label,
                value,
            )

        self.role_filter.currentIndexChanged.connect(
            self.load_employees
        )

        self.status_filter = AnimatedComboBox()

        self.status_filter.addItem(
            "All Statuses",
            "",
        )

        for value, label in STATUS_CHOICES:
            self.status_filter.addItem(
                label,
                value,
            )

        self.status_filter.currentIndexChanged.connect(
            self.load_employees
        )

        self.refresh_button = self._create_toolbar_button(
            "Refresh",
            self.load_employees,
        )

        self.add_button = self._create_toolbar_button(
            "+ Register Employee",
            self.add_employee,
            "primaryButton",
        )

        self.edit_button = self._create_toolbar_button(
            "Edit",
            self.edit_employee,
        )

        self.account_button = self._create_toolbar_button(
            "Create Login",
            self.create_account,
        )

        self.status_button = self._create_toolbar_button(
            "Change Status",
            self.change_status,
            "dangerSoftButton",
        )

        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(self.role_filter)
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(self.refresh_button)
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.edit_button)
        toolbar.addWidget(self.account_button)
        toolbar.addWidget(self.status_button)

        if not self.can_manage:
            self.add_button.hide()
            self.edit_button.hide()
            self.account_button.hide()
            self.status_button.hide()

        main_layout.addWidget(toolbar_card)

        # EMPLOYEE TABLE

        table_card = QFrame()
        table_card.setObjectName("tableCard")

        table_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        table_card.setStyleSheet("""
            QFrame#tableCard {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
            }

            QFrame#tableCard QLabel {
                background-color: transparent;
                border: none;
            }
        """)

        table_layout = QVBoxLayout(table_card)

        table_layout.setContentsMargins(
            10, 10, 10, 10
        )

        table_layout.setSpacing(0)

        self.table = create_table(
            [
                "Employee Number",
                "Employee Name",
                "Phone",
                "Email",
                "Job Title",
                "System Role",
                "Employment Status",
                "Login Account",
            ],
            row_height=48,
        )

        self._configure_table()

        self.table.cellDoubleClicked.connect(
            lambda _row, _column: self.edit_employee()
        )

        self.empty_state = EmptyStateOverlay(
            self.table,
            title="No employees registered",
            subtitle=(
                "Click '+ Register Employee' to add "
                "your first employee."
            ),
        )

        self.empty_state.show_empty()

        table_layout.addWidget(self.table)

        main_layout.addWidget(
            table_card,
            1,
        )

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")

        main_layout.addWidget(self.status_label)

    # TABLE CONFIGURATION

    def _configure_table(self):
        header = self.table.horizontalHeader()

        header.setDefaultAlignment(LEFT_ALIGN)

        header.setStyleSheet("""
            QHeaderView::section {
                background-color: #14243D;
                color: #FFFFFF;
                padding: 11px 8px;
                border: none;
                border-right: 1px solid #263B59;
                border-bottom: 2px solid #2563EB;
                font-size: 12px;
                font-weight: 600;
            }

            QHeaderView::section:hover {
                background-color: #1E3A5F;
            }
        """)

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch,
        )

        for column in (0, 2, 3, 4, 5, 6, 7):
            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        header.setMinimumSectionSize(75)
        header.setStretchLastSection(False)

        self.table.setWordWrap(False)
        self.table.setAlternatingRowColors(True)

        self.table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )

        self.table.setTextElideMode(
            Qt.TextElideMode.ElideRight
        )

        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #FFFFFF;
                alternate-background-color: #F8FAFC;
                gridline-color: #E2E8F0;
                color: #172033;
                selection-background-color: #DBEAFE;
                selection-color: #172033;
            }

            QTableWidget::item {
                padding: 5px 8px;
                border-bottom: 1px solid #E2E8F0;
            }

            QTableWidget::item:selected {
                background-color: #DBEAFE;
                color: #172033;
            }

            QTableCornerButton::section {
                background-color: #14243D;
                border: none;
            }
        """)

    # DATA LOADING

    def refresh_data(self):
        self.load_employees()

    def load_employees(self, *_args):
        generation = self._load_guard.next()

        params = {}

        search = self.search_input.text().strip()
        role = self.role_filter.currentData()
        status = self.status_filter.currentData()

        if search:
            params["search"] = search

        if role:
            params["role"] = role

        if status:
            params["status"] = status

        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Loading...")

        self.status_label.setText(
            "Loading employees..."
        )

        api_client.get(
            EMPLOYEES_ENDPOINT,
            params=params,
            timeout=20,
            owner=self,
            on_success=lambda result: self._on_loaded(
                generation,
                result,
            ),
            on_error=lambda err: self._on_error(
                generation,
                err,
            ),
            on_finished=lambda: self._on_finished(
                generation
            ),
        )

    def _on_loaded(self, generation, result):
        if not self._load_guard.is_current(generation):
            return

        self.employees = extract_results(result)
        self.populate_table()

    def _on_error(self, generation, err):
        if not self._load_guard.is_current(generation):
            return

        if err.kind == "auth":
            self.status_label.setText(
                "Authentication required. Please log in again."
            )
            return

        self.status_label.setText(
            f"Could not load employees: {err.message}"
        )

        handle_api_error(
            self,
            "Employees",
            err,
        )

    def _on_finished(self, generation):
        if self._load_guard.is_current(generation):
            self.refresh_button.setEnabled(True)
            self.refresh_button.setText("Refresh")

    # TABLE POPULATION

    def populate_table(self):
        rows = []

        for employee in self.employees:
            has_login = employee.get(
                "has_login",
                False,
            )

            status = employee.get(
                "employment_status",
                "",
            )

            status_color = (
                "#16A34A"
                if status == "ACTIVE"
                else "#DC2626"
                if status in (
                    "INACTIVE",
                    "SUSPENDED",
                    "TERMINATED",
                )
                else None
            )

            rows.append([
                make_table_item(
                    employee.get("employee_number", ""),
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    employee.get("full_name", ""),
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    employee.get("phone") or "-",
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    employee.get("email") or "-",
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    employee.get("job_title") or "-",
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    _role_label(employee.get("role")),
                    align=LEFT_ALIGN,
                ),

                make_table_item(
                    _status_label(status),
                    align=CENTER_ALIGN,
                    color=status_color,
                ),

                make_table_item(
                    "Created" if has_login else "Not created",
                    align=CENTER_ALIGN,
                    color=(
                        "#16A34A"
                        if has_login
                        else "#64748B"
                    ),
                ),
            ])

        set_table_rows(
            self.table,
            rows,
            alignments=[
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                CENTER_ALIGN,
                CENTER_ALIGN,
            ],
            row_data=self.employees,
        )

        search = self.search_input.text().strip()

        self.empty_state.set_visible_for_count(
            len(self.employees),
            title=(
                "No matching employees"
                if search
                else "No employees registered"
            ),
            subtitle=(
                f'Nothing matched "{search}". Try another search.'
                if search
                else (
                    "Click '+ Register Employee' to add "
                    "your first employee."
                )
            ),
        )

        self.status_label.setText(
            f"{len(self.employees)} employee(s) displayed"
        )

    # EMPLOYEE SELECTION

    def selected_employee(self):
        employee = get_selected_row_data(
            self.table
        )

        if not employee:
            Notification.warning(
                self,
                "Select Employee",
                "Please select an employee first.",
            )
            return None

        return employee

    def _can_manage_selected(self, employee):
        if self.is_admin:
            return True

        if employee.get("role") == "ADMIN":
            Notification.warning(
                self,
                "Permission Denied",
                "Managers cannot manage Administrator records.",
            )
            return False

        return self.can_manage

    # REGISTER EMPLOYEE

    def add_employee(self):
        if not self.can_manage:
            return

        dialog = EmployeeForm(
            is_admin=self.is_admin,
            parent=self,
        )

        if dialog.exec():
            self.load_employees()

    # EDIT EMPLOYEE

    def edit_employee(self):
        if not self.can_manage:
            return

        employee = self.selected_employee()

        if not employee:
            return

        if not self._can_manage_selected(employee):
            return

        dialog = EmployeeForm(
            employee=employee,
            is_admin=self.is_admin,
            parent=self,
        )

        if dialog.exec():
            self.load_employees()

    # CREATE LOGIN ACCOUNT

    def create_account(self):
        if not self.can_manage:
            return

        employee = self.selected_employee()

        if not employee:
            return

        if not self._can_manage_selected(employee):
            return

        if employee.get("has_login"):
            Notification.information(
                self,
                "Login Account",
                "This employee already has a login account.",
            )
            return

        if employee.get("employment_status") != "ACTIVE":
            Notification.warning(
                self,
                "Inactive Employee",
                "Only active employees can receive login accounts.",
            )
            return

        dialog = CreateEmployeeAccountForm(
            employee,
            parent=self,
        )

        if dialog.exec():
            self.load_employees()

    # CHANGE EMPLOYMENT STATUS

    def change_status(self):
        if not self.can_manage:
            return

        employee = self.selected_employee()

        if not employee:
            return

        if not self._can_manage_selected(employee):
            return

        current_status = employee.get(
            "employment_status",
            "ACTIVE",
        )

        choices = [
            label
            for value, label in STATUS_CHOICES
            if value != current_status
        ]

        selected, accepted = QInputDialog.getItem(
            self,
            "Change Employment Status",
            (
                "Select the new status for "
                f"{employee.get('full_name', '')}:"
            ),
            choices,
            0,
            False,
        )

        if not accepted or not selected:
            return

        new_status = next(
            value
            for value, label in STATUS_CHOICES
            if label == selected
        )

        confirm = Notification.question(
            self,
            "Confirm Status Change",
            (
                f"Change {employee.get('full_name', '')} "
                f"from {_status_label(current_status)} "
                f"to {_status_label(new_status)}?"
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if confirm != QMessageBox.StandardButton.Yes:
            return

        self.status_button.setEnabled(False)
        self.status_button.setText("Updating...")

        api_client.post(
            (
                f"{EMPLOYEES_ENDPOINT}"
                f"{employee['id']}/toggle-status/"
            ),
            json={
                "status": new_status,
            },
            timeout=20,
            owner=self,
            on_success=self._on_status_success,
            on_error=self._on_status_error,
            on_finished=self._on_status_finished,
        )

    def _on_status_success(self, _data):
        Notification.success(
            self,
            "Employee status updated successfully.",
            title="Success",
        )

        self.load_employees()

    def _on_status_error(self, err):
        handle_api_error(
            self,
            "Status Update Failed",
            err,
        )

    def _on_status_finished(self):
        self.status_button.setEnabled(True)
        self.status_button.setText("Change Status")