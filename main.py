import sys
import csv
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QSettings, QThread, Signal, QUrl
from pathlib import Path
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QFont,
    QIcon,
    QPixmap,
    QDesktopServices
)
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QProgressBar,
    QFileDialog,
    QListWidget,
)

from database import (
    create_incident_with_evidence,
    get_incident_evidence,
    get_incident_evidence_path,
    validate_evidence_files,
    CATEGORIES,
    SEVERITY_LEVELS,
    INCIDENT_STATUSES,
    MAX_EVIDENCE_FILES,
    get_all_incidents,
    initialize_database,
    update_incident_status,
    get_incident_by_id,
    update_incident_details,
    delete_incident,
    update_incident_severity,
    get_incidents_for_export,
    initialize_activity_history,
    get_activity_history,
)

from ai_service import (
    get_api_key,
    save_api_key,
    remove_api_key,
    analyze_incident,
)


# ==========================================
# F6 - ANALYTICS CHART COLORS
# ==========================================

SEVERITY_COLORS = {
    "Critical": "#FB7185",
    "High": "#FBBF24",
    "Medium": "#7DD3FC",
    "Low": "#86EFAC"
}

STATUS_COLORS = {
    "Open": "#60A5FA",
    "Investigating": "#FBBF24",
    "Resolved": "#4ADE80",
    "Closed": "#94A3B8"
}

# ==========================================
# F6 - CUSTOM DONUT CHART
# ==========================================

class DonutChart(QWidget):

    def __init__(self, colors):
        super().__init__()
        self.dark_mode = True

        self.colors = colors
        self.counts = {
            name: 0 for name in colors
        }

        self.setMinimumSize(180, 220)
        self.setMaximumHeight(250)

    def set_counts(self, counts):

        self.counts = {
            name: int(counts.get(name, 0))
            for name in self.colors
        }

        self.update()
    
    def set_dark_mode(self, enabled):

        self.dark_mode = bool(enabled)

        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)

        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        width = self.width()
        height = self.height()

        diameter = max(
            1, min(width, height) - 52
        )

        left = (width - diameter) / 2
        top = (height - diameter) / 2

        chart_rect = QRectF(
            left, top, diameter, diameter
        )

        # Background ring
        background_pen = QPen(
            QColor(
                "#2D3A50"
                if self.dark_mode
                else "#E2E8F0"
            )
        )
        background_pen.setWidth(23)

        painter.setPen(background_pen)
        painter.drawEllipse(chart_rect)

        total = sum(self.counts.values())

        if total > 0:

            start_angle = 90 * 16

            active_sections = [
                name for name in self.colors
                if self.counts[name] > 0
            ]

            remaining_angle = 360 * 16

            for index, name in enumerate(
                active_sections
            ):

                if index == len(active_sections) - 1:
                    span_angle = remaining_angle
                else:
                    span_angle = round(
                        360 * 16 *
                        self.counts[name] / total
                    )

                segment_pen = QPen(
                    QColor(self.colors[name])
                )

                segment_pen.setWidth(23)
                segment_pen.setCapStyle(
                    Qt.PenCapStyle.FlatCap
                )

                painter.setPen(segment_pen)

                painter.drawArc(
                    chart_rect,
                    start_angle,
                    -span_angle
                )

                start_angle -= span_angle
                remaining_angle -= span_angle

        # Center number
        painter.setPen(
            QColor(
                "#F8FAFC"
                if self.dark_mode
                else "#0F172A"
            )
        )

        font = QFont()
        font.setPixelSize(30)
        font.setBold(True)

        painter.setFont(font)

        painter.drawText(
            QRectF(
                0,
                height / 2 - 28,
                width,
                38
            ),
            Qt.AlignmentFlag.AlignCenter,
            str(total)
        )

        # Center caption
        font.setPixelSize(11)
        font.setBold(False)

        painter.setFont(font)
        painter.setPen(
            QColor(
                "#94A3B8"
                if self.dark_mode
                else "#64748B"
            )
        )

        painter.drawText(
            QRectF(
                0,
                height / 2 + 12,
                width,
                22
            ),
            Qt.AlignmentFlag.AlignCenter,
            "INCIDENTS"
        )

        painter.end()

# ==========================================
# F10 - BACKGROUND AI REQUEST
# ==========================================

class TriageWorker(QThread):

    result_ready = Signal(object)
    request_failed = Signal(str)

    def __init__(
        self,
        api_key,
        model,
        title,
        category,
        description
    ):
        super().__init__()

        self.api_key = api_key
        self.model = model
        self.title = title
        self.category = category
        self.description = description

    def run(self):

        try:
            result = analyze_incident(
                api_key=self.api_key,
                model=self.model,
                title=self.title,
                category=self.category,
                description=self.description
            )

            self.result_ready.emit(result)

        except Exception as error:

            status_code = getattr(
                error,
                "status_code",
                None
            )

            if status_code:
                message = (
                    f"API request failed (HTTP {status_code}). "
                    "Check your API key, model access, "
                    "and billing settings."
                )
            else:
                message = (
                    f"{type(error).__name__}. "
                    "Check your internet connection "
                    "and API configuration."
                )

            self.request_failed.emit(message)

        finally:
            # Avoid retaining the key unnecessarily
            self.api_key = None

# ==========================================
# CYBERGUARD LOGO RESOURCE
# ==========================================

def resource_path(filename):

    base_path = Path(
        getattr(
            sys,
            "_MEIPASS",
            Path(__file__).resolve().parent
        )
    )

    return str(base_path / filename)

class CyberGuardWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(
            "CyberGuard - Security Incident Management"
        )
        self.resize(1400, 850)
        self.setMinimumSize(1050, 680)

        self.nav_buttons = []
        
        # F10 - AI analysis state
        self.ai_busy = False
        self.ai_selected_id = None
        self.ai_result = None
        self.ai_worker = None
        
        # F9 - Load saved appearance settings
        self.settings = QSettings(
            "CyberGuard",
            "CyberGuard"
        )

        saved_theme = str(
            self.settings.value(
                "appearance/theme",
                "dark"
            )
        ).lower()

        self.current_theme = (
            saved_theme
            if saved_theme in ("dark", "light")
            else "dark"
        )

        self.all_incidents = []
        self.activity_history_records = []
        self.filtered_incident_ids = set()

        # Main container
        root = QWidget()
        root.setObjectName("root")

        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.setCentralWidget(root)

        # Left sidebar
        self.sidebar = self.build_sidebar()
        root_layout.addWidget(self.sidebar)

        # Right page container
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")

        self.pages.addWidget(self.build_dashboard_page())
        self.pages.addWidget(self.build_report_page())
        self.pages.addWidget(self.build_manage_page())
        self.pages.addWidget(self.build_status_page())
        self.pages.addWidget(self.build_severity_page())
        self.pages.addWidget(self.build_search_page())
        self.pages.addWidget(self.build_analytics_page())
        self.pages.addWidget(self.build_export_page())
        self.pages.addWidget(self.build_history_page())
        self.pages.addWidget(self.build_theme_page())
        self.pages.addWidget(self.build_ai_page())
        self.pages.addWidget(self.build_api_page())

        root_layout.addWidget(self.pages, 1)

        # Apply theme
        self.apply_theme(self.current_theme)

        # Initial page
        self.show_page(0)

    # ==========================================
    # SIDEBAR
    # ==========================================

    def build_sidebar(self):

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(260)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 24, 18, 18)
        layout.setSpacing(8)

        # Logo and branding
        
        # ==================================
        # CYBERGUARD CUSTOM BRANDING
        # ==================================

        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)

        # Application logo
        logo_label = QLabel()
        logo_label.setFixedSize(58, 58)

        logo_pixmap = QPixmap(
            resource_path("cyberguard.png")
        )

        if not logo_pixmap.isNull():

            logo_label.setPixmap(
                logo_pixmap.scaled(
                    58,
                    58,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            )

        logo_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        brand_row.addWidget(logo_label)

        # Application name
        brand = QLabel("CyberGuard")
        brand.setObjectName("brand")

        brand_row.addWidget(brand)
        brand_row.addStretch()

        layout.addLayout(brand_row)

        subtitle = QLabel(
            "SECURITY INCIDENT MANAGER"
        )
        subtitle.setObjectName("brandSubtitle")
        layout.addWidget(subtitle)

        layout.addSpacing(30)

        section = QLabel("WORKSPACE")
        section.setObjectName("sectionLabel")
        layout.addWidget(section)

        # Only implemented pages
        self.add_nav_button(
            layout, "Dashboard", 0
        )

        self.add_nav_button(
            layout, "F1  Report Incident", 1
        )

        self.add_nav_button(
            layout, "F2  Manage Incidents", 2
        )

        self.add_nav_button(
            layout, "F3  Status Tracking", 3
        )

        self.add_nav_button(
            layout, "F4  Severity Classification", 4
        )

        self.add_nav_button(
            layout, "F5  Search & Filtering", 5
        )

        self.add_nav_button(
            layout, "F6  Analytics", 6
        )

        self.add_nav_button(
            layout, "F7  Report Export", 7
        )
        
        self.add_nav_button(
            layout, "F8  Activity History", 8
        )

        self.add_nav_button(
            layout, "F9  Theme Settings", 9
        )

        self.add_nav_button(
            layout, "F10  AI-Assisted Triage", 10
        )

        self.add_nav_button(
            layout, "F11  API Settings", 11
        )

        layout.addStretch()

        # Sidebar footer
        footer = QLabel("LOCAL MODE  •  SQLite")
        footer.setObjectName("sidebarFooter")
        layout.addWidget(footer)

        return sidebar

    def add_nav_button(self, layout, text, page_index):

        button = QPushButton(text)
        button.setObjectName("navButton")

        button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        button.clicked.connect(
            lambda checked=False, i=page_index:
                self.show_page(i)
        )

        self.nav_buttons.append(button)
        layout.addWidget(button)

    def show_page(self, index):

        self.pages.setCurrentIndex(index)

        # Highlight active menu item
        for i, button in enumerate(self.nav_buttons):

            button.setProperty(
                "active", i == index
            )

            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

        # Refresh data when opening Dashboard or F2
        if index in (0, 2, 3, 4, 5, 6, 7, 8, 10):
            self.refresh_data()

        if index == 11:
            self.update_api_status()

    # ==========================================
    # PAGE HELPERS
    # ==========================================

    def make_page(self, title, subtitle):

        page = QWidget()
        page.setObjectName("page")

        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 26, 30, 28)
        layout.setSpacing(15)

        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")
        layout.addWidget(title_label)

        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("pageSubtitle")
        subtitle_label.setWordWrap(True)

        layout.addWidget(subtitle_label)
        layout.addSpacing(8)

        return page, layout

    def make_panel(self):

        panel = QFrame()
        panel.setObjectName("panel")

        return panel

    def metric_card(self, label):

        card = QFrame()
        card.setObjectName("metricCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(8)

        caption = QLabel(label)
        caption.setObjectName("metricCaption")

        value = QLabel("0")
        value.setObjectName("metricValue")

        layout.addWidget(caption)
        layout.addWidget(value)

        return card, value

    # ==========================================
    # DASHBOARD
    # ==========================================

    def build_dashboard_page(self):

        page, layout = self.make_page(
            "Security Overview",
            "Monitor reported incidents and "
            "manage your security workflow."
        )

        # Statistics
        cards = QHBoxLayout()
        cards.setSpacing(14)

        self.total_card, self.total_value = (
            self.metric_card("TOTAL INCIDENTS")
        )

        self.open_card, self.open_value = (
            self.metric_card("OPEN / INVESTIGATING")
        )

        self.critical_card, self.critical_value = (
            self.metric_card("CRITICAL INCIDENTS")
        )

        self.resolved_card, self.resolved_value = (
            self.metric_card("RESOLVED / CLOSED")
        )

        for card in (
            self.total_card,
            self.open_card,
            self.critical_card,
            self.resolved_card
        ):
            cards.addWidget(card, 1)

        layout.addLayout(cards)
        layout.addSpacing(15)

        # Recent incidents section
        header = QHBoxLayout()

        heading = QLabel("Recent Incidents")
        heading.setObjectName("sectionTitle")

        header.addWidget(heading)
        header.addStretch()

        new_button = QPushButton("+ New Incident")
        new_button.setObjectName("primaryButton")

        new_button.clicked.connect(
            lambda: self.show_page(1)
        )

        header.addWidget(new_button)
        layout.addLayout(header)

        self.recent_table = self.make_incident_table()
        layout.addWidget(self.recent_table, 1)

        return page

    # ==========================================
    # F1 - REPORT INCIDENT
    # ==========================================

    def build_report_page(self):

        page, outer = self.make_page(
            "Report a Security Incident",
            "Register incidents reported to IT "
            "by email, phone, or in person."
        )

        scroll = QScrollArea()
        scroll.setObjectName("contentScroll")
        scroll.setWidgetResizable(True)

        scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )

        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        host = QWidget()

        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 8, 10)
        host_layout.setSpacing(10)

        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(25, 22, 25, 25)
        panel_layout.setSpacing(15)

        panel_title = QLabel("Incident Details")
        panel_title.setObjectName("sectionTitle")

        panel_layout.addWidget(panel_title)

        form = QFormLayout()

        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft
        )

        form.setFormAlignment(
            Qt.AlignmentFlag.AlignTop
        )

        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(13)

        # Title
        self.title_input = QLineEdit()

        self.title_input.setPlaceholderText(
            "Enter a concise incident title"
        )

        form.addRow(
            "Incident Title *",
            self.title_input
        )

        # Category
        self.category_input = QComboBox()

        self.category_input.addItems(CATEGORIES)

        form.addRow(
            "Category",
            self.category_input
        )

        # Severity
        self.report_severity_input = QComboBox()

        self.report_severity_input.addItems(SEVERITY_LEVELS)

        form.addRow(
            "Severity",
            self.report_severity_input
        )

        # Reporter
        self.reporter_input = QLineEdit()

        self.reporter_input.setPlaceholderText(
            "Person reporting the incident"
        )

        form.addRow(
            "Reported By",
            self.reporter_input
        )

        # Reporting method
        self.method_input = QComboBox()

        self.method_input.addItems([
            "Email",
            "Phone",
            "In Person",
            "Other"
        ])

        form.addRow(
            "Reporting Method",
            self.method_input
        )

        # Reporter contact
        self.contact_input = QLineEdit()

        self.contact_input.setPlaceholderText(
            "Optional contact information"
        )

        form.addRow(
            "Reporter Contact",
            self.contact_input
        )

        # Description
        self.description_input = QTextEdit()

        self.description_input.setPlaceholderText(
            "Describe the reported incident..."
        )

        self.description_input.setMinimumHeight(135)

        form.addRow(
            "Description *",
            self.description_input
        )

        panel_layout.addLayout(form)

        # Optional evidence is part of F1, not a new navigation page.
        self.pending_evidence_files = []
        evidence_heading = QLabel("Incident Evidence (Optional)")
        evidence_heading.setObjectName("sectionTitle")
        panel_layout.addWidget(evidence_heading)

        evidence_note = QLabel(
            "Attach up to 5 screenshots or files (10 MB each): "
            "PNG, JPG, WEBP, PDF, TXT, LOG, CSV or JSON."
        )
        evidence_note.setObjectName("pageSubtitle")
        evidence_note.setWordWrap(True)
        panel_layout.addWidget(evidence_note)

        self.evidence_list = QListWidget()
        self.evidence_list.setMinimumHeight(70)
        self.evidence_list.setMaximumHeight(145)
        panel_layout.addWidget(self.evidence_list)

        evidence_buttons = QHBoxLayout()
        add_evidence_button = QPushButton("+ Attach Evidence")
        add_evidence_button.setObjectName("secondaryButton")
        add_evidence_button.clicked.connect(self.choose_evidence_files)
        evidence_buttons.addWidget(add_evidence_button)

        remove_evidence_button = QPushButton("Remove Selected")
        remove_evidence_button.setObjectName("secondaryButton")
        remove_evidence_button.clicked.connect(self.remove_pending_evidence)
        evidence_buttons.addWidget(remove_evidence_button)
        evidence_buttons.addStretch()
        panel_layout.addLayout(evidence_buttons)

        # Save button
        save_button = QPushButton("Save Incident")
        save_button.setObjectName("primaryButton")
        save_button.setMinimumHeight(45)

        save_button.clicked.connect(
            self.save_incident
        )

        panel_layout.addWidget(save_button)

        host_layout.addWidget(panel)
        host_layout.addStretch()

        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        return page

    # ==========================================
    # F1 - EVIDENCE FILE PICKER
    # ==========================================

    def choose_evidence_files(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Attach Incident Evidence",
            "",
            "Evidence files (*.png *.jpg *.jpeg *.webp *.pdf *.txt *.log *.csv *.json)"
        )
        if not file_paths:
            return
        combined = list(dict.fromkeys(
            [*self.pending_evidence_files, *file_paths]
        ))
        try:
            validate_evidence_files(combined)
        except Exception as error:
            QMessageBox.warning(self, "Invalid Evidence", str(error))
            return

        self.pending_evidence_files = combined
        self.evidence_list.clear()
        self.evidence_list.addItems(
            [Path(item).name for item in self.pending_evidence_files]
        )

    def remove_pending_evidence(self):
        selected = sorted(
            {item.row() for item in (
                self.evidence_list.selectedIndexes()
            )}, reverse=True
        )
        for index in selected:
            self.pending_evidence_files.pop(index)
            self.evidence_list.takeItem(index)

    # ==========================================
    # F2 - MANAGE INCIDENTS
    # ==========================================

    def build_manage_page(self):

        page, layout = self.make_page(
            "Manage Incidents",
            "View, edit, and manage recorded "
            "security incidents."
        )

        header = QHBoxLayout()
        header.setSpacing(10)

        heading = QLabel(
            "Recorded Security Incidents"
        )
        heading.setObjectName("sectionTitle")

        header.addWidget(heading)
        header.addStretch()

        # Refresh button
        refresh_button = QPushButton("Refresh List")
        refresh_button.setObjectName("secondaryButton")
        refresh_button.clicked.connect(self.refresh_data)

        header.addWidget(refresh_button)

        # Edit Incident button
        self.edit_button = QPushButton("Edit Incident")
        self.edit_button.setObjectName("secondaryButton")

        self.edit_button.clicked.connect(
            self.edit_selected_incident
        )

        header.addWidget(self.edit_button)

        # Delete Incident button
        self.delete_button = QPushButton("Delete Incident")
        self.delete_button.setObjectName("dangerButton")

        self.delete_button.clicked.connect(
            self.delete_selected_incident
        )

        header.addWidget(self.delete_button)

        layout.addLayout(header)

        # Existing incident table
        self.incident_table = self.make_incident_table()

        layout.addWidget(self.incident_table, 1)

        return page

    # ==========================================
    # F3 - INCIDENT STATUS TRACKING
    # ==========================================

    def build_status_page(self):

        page, layout = self.make_page(
            "Incident Status Tracking",
            "Select a security incident and update "
            "its current investigation status."
        )

        heading = QLabel("Security Incident Records")
        heading.setObjectName("sectionTitle")

        layout.addWidget(heading)

        # Incident selection table
        self.status_table = self.make_incident_table()

        self.status_table.itemSelectionChanged.connect(
            self.on_status_selection_changed
        )

        layout.addWidget(self.status_table, 1)

        # Status update panel
        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            24, 22, 24, 22
        )
        panel_layout.setSpacing(16)

        panel_heading = QLabel("Update Incident Status")
        panel_heading.setObjectName("sectionTitle")

        panel_layout.addWidget(panel_heading)

        self.selected_incident_label = QLabel(
            "Please select an incident from the table."
        )

        panel_layout.addWidget(
            self.selected_incident_label
        )

        # Status controls
        controls = QHBoxLayout()
        controls.setSpacing(15)

        status_label = QLabel("New Status:")
        controls.addWidget(status_label)

        self.status_input = QComboBox()

        self.status_input.addItems(INCIDENT_STATUSES)

        self.status_input.setMinimumWidth(200)

        controls.addWidget(self.status_input)

        self.status_button = QPushButton("Update Status")
        self.status_button.setObjectName("primaryButton")
        self.status_button.setMinimumHeight(42)

        # Disable button until an incident is selected
        self.status_button.setEnabled(False)

        self.status_button.clicked.connect(
            self.update_selected_status
        )

        controls.addWidget(self.status_button)
        controls.addStretch()

        panel_layout.addLayout(controls)

        layout.addWidget(panel)

        return page

    # ==========================================
    # HANDLE INCIDENT SELECTION
    # ==========================================

    def on_status_selection_changed(self):

        selected_rows = (
            self.status_table
            .selectionModel()
            .selectedRows()
        )

        if not selected_rows:

            self.selected_incident_label.setText(
                "Please select an incident from the table."
            )

            self.status_button.setEnabled(False)
            return

        row = selected_rows[0].row()

        id_item = self.status_table.item(row, 0)
        title_item = self.status_table.item(row, 1)
        current_status_item = self.status_table.item(row, 4)

        if not all((id_item, title_item, current_status_item)):
            self.status_button.setEnabled(False)
            return

        incident_id = id_item.text()
        incident_title = title_item.text()
        current_status = current_status_item.text()

        self.selected_incident_label.setText(
            f"Selected Incident: {incident_id} - "
            f"{incident_title}"
        )

        self.status_input.setCurrentText(current_status)

        self.status_button.setEnabled(True)

    # ==========================================
    # SAVE STATUS CHANGE TO SQLITE
    # ==========================================

    def update_selected_status(self):

        selected_rows = (
            self.status_table
            .selectionModel()
            .selectedRows()
        )

        if not selected_rows:

            QMessageBox.warning(
                self,
                "No Incident Selected",
                "Please select an incident first."
            )
            return

        row = selected_rows[0].row()

        id_item = self.status_table.item(row, 0)
        status_item = self.status_table.item(row, 4)

        if id_item is None or status_item is None:
            return

        incident_number = id_item.text()
        current_status = status_item.text()
        new_status = self.status_input.currentText()

        if current_status == new_status:

            QMessageBox.information(
                self,
                "No Changes",
                "This incident already has "
                "the selected status."
            )
            return

        try:
            incident_id = int(
                incident_number.replace("INC-", "")
            )

            update_incident_status(
                incident_id,
                new_status
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Status Update Error",
                f"Unable to update status:\n{error}"
            )
            return

        # Refresh dashboard and incident tables
        self.refresh_data()

        QMessageBox.information(
            self,
            "Status Updated",
            f"{incident_number} was successfully "
            f"updated to {new_status}."
        )
    
    # ==========================================
    # F2 - SELECT INCIDENT
    # ==========================================

    def get_selected_manage_incident_id(self):

        selected_rows = (
            self.incident_table
            .selectionModel()
            .selectedRows()
        )

        if not selected_rows:

            QMessageBox.warning(
                self,
                "No Incident Selected",
                "Please select an incident from the table."
            )
            return None

        row = selected_rows[0].row()
        id_item = self.incident_table.item(row, 0)

        if id_item is None:
            return None

        try:
            return int(id_item.text().replace("INC-", ""))

        except ValueError:

            QMessageBox.warning(
                self,
                "Invalid Incident",
                "Unable to identify the selected incident."
            )
            return None

    # ==========================================
    # F2 - EDIT INCIDENT
    # ==========================================

    def edit_selected_incident(self):

        incident_id = self.get_selected_manage_incident_id()

        if incident_id is None:
            return

        try:
            incident = get_incident_by_id(incident_id)

            if incident is None:
                raise ValueError("Incident not found.")

        except Exception as error:

            QMessageBox.critical(
                self,
                "Database Error",
                f"Unable to load incident:\n{error}"
            )
            return

        # Create edit dialog
        dialog = QDialog(self)
        dialog.setWindowTitle(
            f"Edit Incident - INC-{incident_id:04d}"
        )
        dialog.resize(650, 580)
        dialog.setMinimumWidth(520)

        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.setContentsMargins(25, 25, 25, 25)
        dialog_layout.setSpacing(18)

        heading = QLabel(
            f"Edit Incident INC-{incident_id:04d}"
        )
        heading.setObjectName("sectionTitle")

        dialog_layout.addWidget(heading)

        form = QFormLayout()
        form.setSpacing(12)

        # Incident title
        title_input = QLineEdit(incident["title"])
        form.addRow("Incident Title *", title_input)

        # Category
        category_input = QComboBox()
        category_input.addItems(CATEGORIES)

        category_input.setCurrentText(
            incident["category"]
        )
        form.addRow("Category", category_input)

        # Severity
        severity_input = QComboBox()
        severity_input.addItems(SEVERITY_LEVELS)

        severity_input.setCurrentText(
            incident["severity"]
        )
        form.addRow("Severity", severity_input)

        # Reporter
        reporter_input = QLineEdit(
            incident["reported_by"] or ""
        )
        form.addRow("Reported By", reporter_input)

        # Reporting method
        method_input = QComboBox()
        method_input.addItems([
            "Email",
            "Phone",
            "In Person",
            "Other"
        ])

        method_input.setCurrentText(
            incident["reporting_method"] or "Email"
        )
        form.addRow("Reporting Method", method_input)

        # Reporter contact
        contact_input = QLineEdit(
            incident["reporter_contact"] or ""
        )
        form.addRow("Reporter Contact", contact_input)

        # Description
        description_input = QTextEdit()
        description_input.setPlainText(
            incident["description"]
        )
        description_input.setMinimumHeight(110)

        form.addRow(
            "Description *",
            description_input
        )

        dialog_layout.addLayout(form)

        # Evidence was attached on F1; view it from the existing edit dialog.
        evidence_rows = get_incident_evidence(incident_id)
        if evidence_rows:
            dialog.resize(680, 730)
            attachment_header = QLabel("Attached Evidence")
            attachment_header.setObjectName("sectionTitle")
            dialog_layout.addWidget(attachment_header)

            saved_evidence_list = QListWidget()
            for evidence in evidence_rows:
                saved_evidence_list.addItem(
                    f"{evidence['original_name']} "
                    f"({evidence['file_size'] / 1024:.1f} KB)"
                )
            saved_evidence_list.setMaximumHeight(100)
            dialog_layout.addWidget(saved_evidence_list)

            open_evidence_button = QPushButton("Open Selected Evidence")
            open_evidence_button.setObjectName("secondaryButton")

            def open_selected_evidence():
                index = saved_evidence_list.currentRow()
                if index < 0:
                    return
                evidence = evidence_rows[index]
                stored_path = get_incident_evidence_path(
                    incident_id, evidence['stored_name']
                )
                if not stored_path.is_file():
                    QMessageBox.warning(
                        dialog, "Missing File",
                        "This evidence file is no longer available."
                    )
                    return
                if not QDesktopServices.openUrl(
                    QUrl.fromLocalFile(str(stored_path))
                ):
                    QMessageBox.warning(
                        dialog, "Open Failed",
                        "No suitable application could open this file."
                    )

            open_evidence_button.clicked.connect(open_selected_evidence)
            dialog_layout.addWidget(open_evidence_button)

        # Action buttons
        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel_button = QPushButton("Cancel")
        cancel_button.setObjectName("secondaryButton")
        cancel_button.clicked.connect(dialog.reject)

        buttons.addWidget(cancel_button)

        save_button = QPushButton("Save Changes")
        save_button.setObjectName("primaryButton")

        buttons.addWidget(save_button)
        dialog_layout.addLayout(buttons)

        # Save changes to SQLite
        def save_changes():

            title = title_input.text().strip()
            description = (
                description_input.toPlainText().strip()
            )

            if not title or not description:

                QMessageBox.warning(
                    dialog,
                    "Missing Information",
                    "Incident title and description "
                    "are required."
                )
                return

            try:
                update_incident_details(
                    incident_id=incident_id,
                    title=title,
                    category=category_input.currentText(),
                    severity=severity_input.currentText(),
                    description=description,
                    reported_by=reporter_input.text().strip(),
                    reporting_method=method_input.currentText(),
                    reporter_contact=contact_input.text().strip()
                )

            except Exception as error:

                QMessageBox.critical(
                    dialog,
                    "Update Error",
                    f"Unable to update incident:\n{error}"
                )
                return

            dialog.accept()

        save_button.clicked.connect(save_changes)

        # Refresh tables after successful editing
        if dialog.exec() == QDialog.DialogCode.Accepted:

            self.refresh_data()

            QMessageBox.information(
                self,
                "Incident Updated",
                f"INC-{incident_id:04d} was "
                "successfully updated."
            )

    # ==========================================
    # F2 - DELETE INCIDENT
    # ==========================================

    def delete_selected_incident(self):

        incident_id = self.get_selected_manage_incident_id()

        if incident_id is None:
            return

        incident_number = f"INC-{incident_id:04d}"

        # Ask for confirmation
        confirmation = QMessageBox.question(
            self,
            "Confirm Incident Deletion",
            f"Are you sure you want to permanently "
            f"delete {incident_number}?\n\n"
            "This action cannot be undone.",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            delete_incident(incident_id)

        except Exception as error:

            QMessageBox.critical(
                self,
                "Deletion Error",
                f"Unable to delete incident:\n{error}"
            )
            return

        # Refresh dashboard and all incident tables
        self.refresh_data()
        self.incident_table.clearSelection()

        QMessageBox.information(
            self,
            "Incident Deleted",
            f"{incident_number} was successfully deleted."
        )
    
    # ==========================================
    # F4 - SEVERITY CLASSIFICATION
    # ==========================================

    def build_severity_page(self):

        page, layout = self.make_page(
            "Severity Classification",
            "Prioritize security incidents and "
            "update their severity levels."
        )

        heading = QLabel("Incident Priority Queue")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        info = QLabel(
            "Priority order: CRITICAL > HIGH > "
            "MEDIUM > LOW. Open incidents appear "
            "first within each priority level."
        )

        info.setObjectName("pageSubtitle")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Prioritized incident table
        self.severity_table = self.make_incident_table()

        self.severity_table.itemSelectionChanged.connect(
            self.on_severity_selection_changed
        )

        layout.addWidget(self.severity_table, 1)

        # Severity update panel
        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            24, 22, 24, 22
        )
        panel_layout.setSpacing(15)

        panel_heading = QLabel("Update Severity Level")
        panel_heading.setObjectName("sectionTitle")

        panel_layout.addWidget(panel_heading)

        self.selected_severity_label = QLabel(
            "Please select an incident from the table."
        )

        self.selected_severity_label.setWordWrap(True)

        panel_layout.addWidget(
            self.selected_severity_label
        )

        controls = QHBoxLayout()
        controls.setSpacing(15)

        severity_label = QLabel("New Severity:")
        controls.addWidget(severity_label)

        self.classification_severity_input = QComboBox()

        self.classification_severity_input.addItems(SEVERITY_LEVELS)

        self.classification_severity_input.setMinimumWidth(180)

        controls.addWidget(self.classification_severity_input)

        self.severity_button = QPushButton(
            "Update Severity"
        )

        self.severity_button.setObjectName(
            "primaryButton"
        )

        self.severity_button.setMinimumHeight(42)
        self.severity_button.setEnabled(False)

        self.severity_button.clicked.connect(
            self.update_selected_severity
        )

        controls.addWidget(self.severity_button)
        controls.addStretch()

        panel_layout.addLayout(controls)

        layout.addWidget(panel)

        return page

    # ==========================================
    # F4 - INCIDENT SELECTION
    # ==========================================

    def on_severity_selection_changed(self):

        selected_rows = (
            self.severity_table
            .selectionModel()
            .selectedRows()
        )

        if not selected_rows:

            self.selected_severity_label.setText(
                "Please select an incident from the table."
            )

            self.severity_button.setEnabled(False)
            return

        row = selected_rows[0].row()

        id_item = self.severity_table.item(row, 0)
        title_item = self.severity_table.item(row, 1)
        severity_item = self.severity_table.item(row, 3)

        if not all((id_item, title_item, severity_item)):
            self.severity_button.setEnabled(False)
            return

        incident_number = id_item.text()
        incident_title = title_item.text()
        current_severity = severity_item.text()

        self.selected_severity_label.setText(
            f"Selected Incident: {incident_number} - "
            f"{incident_title}"
        )

        self.classification_severity_input.setCurrentText(
            current_severity
        )

        self.severity_button.setEnabled(True)

    # ==========================================
    # F4 - SAVE SEVERITY CHANGE
    # ==========================================

    def update_selected_severity(self):

        selected_rows = (
            self.severity_table
            .selectionModel()
            .selectedRows()
        )

        if not selected_rows:

            QMessageBox.warning(
                self,
                "No Incident Selected",
                "Please select an incident first."
            )
            return

        row = selected_rows[0].row()

        id_item = self.severity_table.item(row, 0)
        severity_item = self.severity_table.item(row, 3)

        if id_item is None or severity_item is None:
            return

        incident_number = id_item.text()
        current_severity = severity_item.text()
        new_severity = self.classification_severity_input.currentText()

        if current_severity == new_severity:

            QMessageBox.information(
                self,
                "No Changes",
                "This incident already has "
                "the selected severity level."
            )
            return

        try:

            incident_id = int(
                incident_number.replace("INC-", "")
            )

            update_incident_severity(
                incident_id,
                new_severity
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Severity Update Error",
                f"Unable to update severity:\n{error}"
            )
            return

        # Refresh all tables and dashboard
        self.refresh_data()

        QMessageBox.information(
            self,
            "Severity Updated",
            f"{incident_number} severity was "
            f"successfully updated to {new_severity}."
        )
    
    # ==========================================
    # F5 - SEARCH & FILTERING
    # ==========================================

    def build_search_page(self):

        page, layout = self.make_page(
            "Search & Filtering",
            "Find security incidents using keywords "
            "and advanced filters."
        )

        # Search and filter panel
        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            24, 22, 24, 22
        )
        panel_layout.setSpacing(15)

        heading = QLabel("Search Incidents")
        heading.setObjectName("sectionTitle")

        panel_layout.addWidget(heading)

        # Keyword search field
        self.search_input = QLineEdit()

        self.search_input.setPlaceholderText(
            "Search by incident ID, title, category, "
            "severity, status, or reporter..."
        )

        self.search_input.setMinimumHeight(42)

        panel_layout.addWidget(self.search_input)

        # Filter controls
        filters_layout = QHBoxLayout()
        filters_layout.setSpacing(15)

        # Category filter
        category_group = QVBoxLayout()

        category_label = QLabel("Category")
        category_group.addWidget(category_label)

        self.search_category = QComboBox()

        self.search_category.addItems(["All Categories", *CATEGORIES])

        category_group.addWidget(
            self.search_category
        )

        filters_layout.addLayout(
            category_group, 1
        )

        # Severity filter
        severity_group = QVBoxLayout()

        severity_label = QLabel("Severity")
        severity_group.addWidget(severity_label)

        self.search_severity = QComboBox()

        self.search_severity.addItems(["All Severities", *SEVERITY_LEVELS])

        severity_group.addWidget(
            self.search_severity
        )

        filters_layout.addLayout(
            severity_group, 1
        )

        # Status filter
        status_group = QVBoxLayout()

        status_label = QLabel("Status")
        status_group.addWidget(status_label)

        self.search_status = QComboBox()

        self.search_status.addItems(["All Statuses", *INCIDENT_STATUSES])

        status_group.addWidget(
            self.search_status
        )

        filters_layout.addLayout(
            status_group, 1
        )

        panel_layout.addLayout(filters_layout)

        # Clear filters button
        clear_row = QHBoxLayout()
        clear_row.addStretch()

        clear_button = QPushButton(
            "Clear Filters"
        )

        clear_button.setObjectName(
            "secondaryButton"
        )

        clear_button.clicked.connect(
            self.clear_search_filters
        )

        clear_row.addWidget(clear_button)

        panel_layout.addLayout(clear_row)

        layout.addWidget(panel)

        # Search results heading
        results_row = QHBoxLayout()

        results_heading = QLabel(
            "Search Results"
        )

        results_heading.setObjectName(
            "sectionTitle"
        )

        results_row.addWidget(results_heading)
        results_row.addStretch()

        self.search_result_count = QLabel(
            "Showing 0 of 0 incidents"
        )

        results_row.addWidget(
            self.search_result_count
        )

        layout.addLayout(results_row)

        # Search results table
        self.search_table = (
            self.make_incident_table()
        )

        layout.addWidget(
            self.search_table, 1
        )

        # Connect live search signals
        self.search_input.textChanged.connect(
            lambda _text: self.apply_search_filters()
        )

        self.search_category.currentIndexChanged.connect(
            lambda _index: self.apply_search_filters()
        )

        self.search_severity.currentIndexChanged.connect(
            lambda _index: self.apply_search_filters()
        )

        self.search_status.currentIndexChanged.connect(
            lambda _index: self.apply_search_filters()
        )

        return page

    # ==========================================
    # F5 - APPLY SEARCH FILTERS
    # ==========================================

    def apply_search_filters(self, update_table=True):

        # Read user search criteria
        keyword = (
            self.search_input.text()
            .strip()
            .casefold()
        )

        category = self.search_category.currentText()
        severity = self.search_severity.currentText()
        status = self.search_status.currentText()

        matching_incidents = []

        # Filter incidents already loaded from SQLite
        for incident in self.all_incidents:

            incident_number = (
                f"INC-{incident['id']:04d}"
            )

            searchable_values = [
                incident_number,
                str(incident["id"]),
                incident["title"] or "",
                incident["category"] or "",
                incident["severity"] or "",
                incident["status"] or "",
                incident["reported_by"] or ""
            ]

            # Keyword match
            if keyword:

                keyword_found = any(
                    keyword in str(value).casefold()
                    for value in searchable_values
                )

                if not keyword_found:
                    continue

            # Category match
            if category != "All Categories":

                if incident["category"] != category:
                    continue

            # Severity match
            if severity != "All Severities":

                if incident["severity"] != severity:
                    continue

            # Status match
            if status != "All Statuses":

                if incident["status"] != status:
                    continue

            # Incident passed all filters
            matching_incidents.append(incident)

        # Store matching incident IDs for F7
        self.filtered_incident_ids = {
            int(incident["id"])
            for incident in matching_incidents
        }

        # Only fill the search table if it is the page in use.
        if update_table:
            self.fill_table(
                self.search_table,
                matching_incidents
            )

        # Update result counter
        self.search_result_count.setText(
            f"Showing {len(matching_incidents)} "
            f"of {len(self.all_incidents)} incidents"
        )

    # ==========================================
    # F5 - CLEAR ALL FILTERS
    # ==========================================

    def clear_search_filters(self):

        self.search_input.clear()

        self.search_category.setCurrentIndex(0)
        self.search_severity.setCurrentIndex(0)
        self.search_status.setCurrentIndex(0)

        self.apply_search_filters()
    
    # ==========================================
    # F6 - ANALYTICS PAGE
    # ==========================================

    def build_analytics_page(self):

        page, layout = self.make_page(
            "Security Analytics",
            "Analyze security incidents by "
            "severity, status, and category."
        )

        # Refresh button and total incidents
        header = QHBoxLayout()

        self.analytics_total_label = QLabel(
            "Total Incidents: 0"
        )
        self.analytics_total_label.setObjectName(
            "analyticsTotal"
        )

        header.addWidget(
            self.analytics_total_label
        )
        header.addStretch()

        refresh_button = QPushButton(
            "Refresh Analytics"
        )
        refresh_button.setObjectName(
            "secondaryButton"
        )

        refresh_button.clicked.connect(
            self.refresh_data
        )

        header.addWidget(refresh_button)

        layout.addLayout(header)

        # Scrollable chart area
        scroll = QScrollArea()
        scroll.setObjectName("contentScroll")
        scroll.setWidgetResizable(True)

        scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )

        content_widget = QWidget()
        content_widget.setObjectName(
            "analyticsContent"
        )

        content_layout = QVBoxLayout(
            content_widget
        )
        content_layout.setContentsMargins(
            0, 5, 8, 10
        )
        content_layout.setSpacing(18)

        # Severity and Status charts
        charts_row = QHBoxLayout()
        charts_row.setSpacing(18)

        (
            severity_panel,
            self.severity_chart,
            self.severity_legend
        ) = self.make_donut_panel(
            "Severity Distribution",
            SEVERITY_COLORS
        )

        (
            status_panel,
            self.status_chart,
            self.status_legend
        ) = self.make_donut_panel(
            "Status Distribution",
            STATUS_COLORS
        )

        charts_row.addWidget(
            severity_panel, 1
        )
        charts_row.addWidget(
            status_panel, 1
        )

        content_layout.addLayout(charts_row)

        # Category statistics panel
        category_panel = QFrame()
        category_panel.setObjectName(
            "analyticsPanel"
        )

        category_layout = QVBoxLayout(
            category_panel
        )
        category_layout.setContentsMargins(
            24, 22, 24, 25
        )
        category_layout.setSpacing(15)

        category_heading = QLabel(
            "Incidents by Category"
        )
        category_heading.setObjectName(
            "sectionTitle"
        )

        category_layout.addWidget(
            category_heading
        )

        category_description = QLabel(
            "Number of reported security incidents "
            "in each category."
        )
        category_description.setObjectName(
            "pageSubtitle"
        )

        category_layout.addWidget(
            category_description
        )

        # Dynamic category bars
        self.category_bars_layout = QVBoxLayout()
        self.category_bars_layout.setSpacing(13)

        category_layout.addLayout(
            self.category_bars_layout
        )

        content_layout.addWidget(
            category_panel
        )

        content_layout.addStretch()

        scroll.setWidget(content_widget)
        layout.addWidget(scroll, 1)

        return page

    # ==========================================
    # F6 - CREATE DONUT CHART PANEL
    # ==========================================

    def make_donut_panel(self, title, colors):

        panel = QFrame()
        panel.setObjectName("analyticsPanel")

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            22, 20, 22, 20
        )
        panel_layout.setSpacing(10)

        heading = QLabel(title)
        heading.setObjectName("sectionTitle")

        panel_layout.addWidget(heading)

        chart = DonutChart(colors)

        panel_layout.addWidget(
            chart,
            0,
            Qt.AlignmentFlag.AlignHCenter
        )

        # Chart legend
        legend_labels = {}

        for name, color in colors.items():

            legend_row = QHBoxLayout()
            legend_row.setSpacing(8)

            color_dot = QLabel("●")
            color_dot.setStyleSheet(
                f"color: {color}; font-size: 16px;"
            )

            legend_row.addWidget(color_dot)

            name_label = QLabel(f"{name}: 0")

            legend_row.addWidget(
                name_label
            )

            legend_row.addStretch()

            panel_layout.addLayout(
                legend_row
            )

            legend_labels[name] = name_label

        return panel, chart, legend_labels

    # ==========================================
    # F6 - UPDATE ANALYTICS DATA
    # ==========================================

    def refresh_analytics(self, incidents):

        severity_counts = {
            name: 0 for name in SEVERITY_COLORS
        }

        status_counts = {
            name: 0 for name in STATUS_COLORS
        }

        category_counts = {}

        # Count all incidents
        for incident in incidents:

            severity = incident["severity"]
            status = incident["status"]
            category = incident["category"] or "Other"

            severity_counts[severity] = (
                severity_counts.get(severity, 0) + 1
            )

            status_counts[status] = (
                status_counts.get(status, 0) + 1
            )

            category_counts[category] = (
                category_counts.get(category, 0) + 1
            )

        # Update total incident count
        self.analytics_total_label.setText(
            f"Total Incidents: {len(incidents)}"
        )

        # Update donut charts
        self.severity_chart.set_counts(
            severity_counts
        )

        self.status_chart.set_counts(
            status_counts
        )

        # Update legend numbers
        for name, label in (
            self.severity_legend.items()
        ):

            label.setText(
                f"{name}: {severity_counts.get(name, 0)}"
            )

        for name, label in (
            self.status_legend.items()
        ):

            label.setText(
                f"{name}: {status_counts.get(name, 0)}"
            )

        # Remove old category bars
        while self.category_bars_layout.count():

            item = (
                self.category_bars_layout.takeAt(0)
            )

            if item.widget() is not None:
                item.widget().deleteLater()

        # Handle an empty database
        if not category_counts:

            empty_label = QLabel(
                "No incidents recorded yet."
            )

            self.category_bars_layout.addWidget(
                empty_label
            )

            return

        # Sort categories by incident count
        sorted_categories = sorted(
            category_counts,
            key=lambda name: (
                -category_counts[name],
                name
            )
        )

        max_count = max(
            category_counts.values()
        )

        # Draw category bar chart
        for category in sorted_categories:

            count = category_counts[category]

            row_widget = QWidget()
            row_layout = QHBoxLayout(
                row_widget
            )

            row_layout.setContentsMargins(
                0, 0, 0, 0
            )
            row_layout.setSpacing(12)

            category_label = QLabel(
                category
            )
            category_label.setFixedWidth(210)
            category_label.setWordWrap(True)

            row_layout.addWidget(
                category_label
            )

            bar = QProgressBar()
            bar.setObjectName("analyticsBar")

            bar.setRange(0, max_count)
            bar.setValue(count)
            bar.setTextVisible(False)
            bar.setFixedHeight(18)

            row_layout.addWidget(
                bar, 1
            )

            count_label = QLabel(
                str(count)
            )

            count_label.setFixedWidth(35)
            count_label.setAlignment(
                Qt.AlignmentFlag.AlignRight |
                Qt.AlignmentFlag.AlignVCenter
            )

            row_layout.addWidget(
                count_label
            )

            self.category_bars_layout.addWidget(
                row_widget
            )
    
    # ==========================================
    # F7 - CSV REPORT EXPORT PAGE
    # ==========================================

    def build_export_page(self):

        page, layout = self.make_page(
            "Security Incident Reports",
            "Export recorded security incidents "
            "to CSV files compatible with Excel."
        )

        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            25, 22, 25, 25
        )
        panel_layout.setSpacing(16)

        heading = QLabel("Generate CSV Report")
        heading.setObjectName("sectionTitle")
        panel_layout.addWidget(heading)

        description = QLabel(
            "Export all incidents or only the results "
            "matching your current F5 Search & Filtering "
            "settings. Reports include incident details, "
            "reporter information, and timestamps."
        )

        description.setWordWrap(True)
        description.setObjectName("pageSubtitle")
        panel_layout.addWidget(description)

        # Export scope
        scope_row = QHBoxLayout()
        scope_row.setSpacing(15)

        scope_label = QLabel("Export Scope:")
        scope_row.addWidget(scope_label)

        self.export_scope = QComboBox()

        self.export_scope.addItems([
            "All Incidents",
            "Current F5 Search Results"
        ])

        self.export_scope.setMinimumWidth(270)

        scope_row.addWidget(self.export_scope)
        scope_row.addStretch()

        panel_layout.addLayout(scope_row)

        # Number of incidents to export
        self.export_count_label = QLabel(
            "0 incidents selected for export"
        )

        panel_layout.addWidget(
            self.export_count_label
        )

        # Export button
        self.export_button = QPushButton(
            "Export CSV Report"
        )

        self.export_button.setObjectName(
            "primaryButton"
        )

        self.export_button.setMinimumHeight(46)

        self.export_button.clicked.connect(
            self.export_incidents_csv
        )

        panel_layout.addWidget(
            self.export_button
        )

        layout.addWidget(panel)

        # Preview section
        preview_heading = QLabel(
            "Report Preview"
        )

        preview_heading.setObjectName(
            "sectionTitle"
        )

        layout.addWidget(preview_heading)

        preview_note = QLabel(
            "Preview shows the main incident fields. "
            "The exported CSV also includes descriptions, "
            "contact details, and update timestamps."
        )

        preview_note.setObjectName(
            "pageSubtitle"
        )

        preview_note.setWordWrap(True)
        layout.addWidget(preview_note)

        # Report preview table
        self.export_table = self.make_incident_table()

        layout.addWidget(self.export_table, 1)

        # Store currently selected report records
        self.export_rows = []

        # Change preview when export scope changes
        self.export_scope.currentIndexChanged.connect(
            lambda _index: self.refresh_export_preview()
        )

        return page

    # ==========================================
    # F7 - REFRESH REPORT PREVIEW
    # ==========================================

    def refresh_export_preview(self):

        if self.export_scope.currentIndex() == 1:

            # Use the current F5 search results
            selected_ids = self.filtered_incident_ids

            selected_incidents = [
                incident
                for incident in self.all_incidents
                if int(incident["id"]) in selected_ids
            ]

        else:

            # Export all available incidents
            selected_incidents = list(
                self.all_incidents
            )

        self.export_rows = selected_incidents

        # Update preview table
        self.fill_table(
            self.export_table,
            selected_incidents
        )

        count = len(selected_incidents)

        self.export_count_label.setText(
            f"{count} incident(s) selected for export"
        )

        # Prevent exporting an empty report
        self.export_button.setEnabled(
            count > 0
        )

    # ==========================================
    # F7 - EXPORT INCIDENTS TO CSV
    # ==========================================

    def export_incidents_csv(self):

        if not self.export_rows:

            QMessageBox.warning(
                self,
                "No Incidents",
                "There are no incidents to export."
            )
            return

        # Collect IDs shown in report preview
        selected_ids = {
            int(incident["id"])
            for incident in self.export_rows
        }

        try:
            # Fetch complete incident details
            all_records = get_incidents_for_export()

            records = [
                record
                for record in all_records
                if int(record["id"]) in selected_ids
            ]

        except Exception as error:

            QMessageBox.critical(
                self,
                "Database Error",
                f"Unable to prepare report:\n{error}"
            )
            return

        if not records:

            QMessageBox.warning(
                self,
                "No Records",
                "No matching records were found. "
                "Please refresh the report."
            )
            return

        # Generate default report filename
        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        report_type = (
            "Filtered"
            if self.export_scope.currentIndex() == 1
            else "All"
        )

        filename = (
            f"CyberGuard_{report_type}_Incidents_"
            f"{timestamp}.csv"
        )

        suggested_path = str(
            Path.home() / filename
        )

        # Let user choose where to save
        file_dialog = QFileDialog(
            self,
            "Save CyberGuard CSV Report",
            suggested_path,
            "CSV Files (*.csv)"
        )

        file_dialog.setAcceptMode(
            QFileDialog.AcceptMode.AcceptSave
        )

        file_dialog.setDefaultSuffix("csv")

        if not file_dialog.exec():
            return

        file_path = file_dialog.selectedFiles()[0]

        # Protect text fields from Excel formula execution
        def safe_csv_value(value):

            if value is None:
                return ""

            text = str(value)

            if text.lstrip(
                "\ufeff \t\r\n"
            ).startswith(("=", "+", "-", "@")):

                return "'" + text

            return text

        # CSV column headers
        headers = [
            "Incident ID",
            "Title",
            "Category",
            "Severity",
            "Status",
            "Description",
            "Reported By",
            "Reporting Method",
            "Reporter Contact",
            "Created At",
            "Updated At"
        ]

        try:

            with open(
                file_path,
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as file:

                writer = csv.writer(file)

                writer.writerow(headers)

                for record in records:

                    writer.writerow([
                        f"INC-{record['id']:04d}",
                        safe_csv_value(record["title"]),
                        safe_csv_value(record["category"]),
                        safe_csv_value(record["severity"]),
                        safe_csv_value(record["status"]),
                        safe_csv_value(record["description"]),
                        safe_csv_value(record["reported_by"]),
                        safe_csv_value(record["reporting_method"]),
                        safe_csv_value(record["reporter_contact"]),
                        safe_csv_value(record["created_at"]),
                        safe_csv_value(record["updated_at"])
                    ])

        except Exception as error:

            QMessageBox.critical(
                self,
                "Export Error",
                f"Unable to save CSV report:\n{error}"
            )
            return

        QMessageBox.information(
            self,
            "Report Exported",
            f"{len(records)} incident(s) were "
            f"successfully exported.\n\n"
            f"File location:\n{file_path}"
        )
    
    # ==========================================
    # F8 - ACTIVITY HISTORY PAGE
    # ==========================================

    def build_history_page(self):

        page, layout = self.make_page(
            "Incident Activity History",
            "Review recorded security incident "
            "changes and historical activities."
        )

        # Page heading and refresh button
        header = QHBoxLayout()

        heading = QLabel("Activity Log")
        heading.setObjectName("sectionTitle")

        header.addWidget(heading)
        header.addStretch()

        refresh_button = QPushButton(
            "Refresh History"
        )

        refresh_button.setObjectName(
            "secondaryButton"
        )

        refresh_button.clicked.connect(
            self.refresh_activity_history
        )

        header.addWidget(refresh_button)
        layout.addLayout(header)

        # Filter panel
        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            22, 20, 22, 20
        )
        panel_layout.setSpacing(12)

        filter_heading = QLabel(
            "Filter Activity Records"
        )

        filter_heading.setObjectName(
            "sectionTitle"
        )

        panel_layout.addWidget(filter_heading)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(15)

        # Search field
        self.history_search_input = QLineEdit()

        self.history_search_input.setPlaceholderText(
            "Search by incident ID, title, "
            "action, or details..."
        )

        filter_row.addWidget(
            self.history_search_input, 2
        )

        # Activity type filter
        self.history_action_filter = QComboBox()

        self.history_action_filter.addItems([
            "All Activities",
            "Created",
            "Edited",
            "Status Changed",
            "Severity Changed",
            "Deleted"
        ])

        filter_row.addWidget(
            self.history_action_filter, 1
        )

        panel_layout.addLayout(filter_row)

        layout.addWidget(panel)

        # Result counter
        self.history_count_label = QLabel(
            "Showing 0 of 0 activity records"
        )

        self.history_count_label.setObjectName(
            "pageSubtitle"
        )

        layout.addWidget(
            self.history_count_label
        )

        # Activity history table
        self.history_table = QTableWidget()

        self.history_table.setColumnCount(5)

        self.history_table.setHorizontalHeaderLabels([
            "Timestamp",
            "Incident ID",
            "Incident Title",
            "Action",
            "Details"
        ])

        self.history_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.history_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.history_table.setAlternatingRowColors(True)
        self.history_table.setShowGrid(False)

        self.history_table.verticalHeader().setVisible(
            False
        )

        self.history_table.verticalHeader().setDefaultSectionSize(
            43
        )

        self.history_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.history_table.horizontalHeader().setDefaultSectionSize(135)

        self.history_table.horizontalHeader().setSectionResizeMode(
            4,
            QHeaderView.ResizeMode.Stretch
        )

        layout.addWidget(
            self.history_table, 1
        )

        # Live filter signals
        self.history_search_input.textChanged.connect(
            lambda _text: self.apply_history_filters()
        )

        self.history_action_filter.currentIndexChanged.connect(
            lambda _index: self.apply_history_filters()
        )

        return page

    # ==========================================
    # F8 - REFRESH ACTIVITY HISTORY
    # ==========================================

    def refresh_activity_history(self):

        try:

            self.activity_history_records = (
                get_activity_history()
            )

            self.apply_history_filters()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Activity History Error",
                f"Unable to load activity history:\n{error}"
            )

    # ==========================================
    # F8 - FILTER AND DISPLAY ACTIVITIES
    # ==========================================

    def apply_history_filters(self):

        keyword = (
            self.history_search_input.text()
            .strip()
            .casefold()
        )

        selected_action = (
            self.history_action_filter.currentText()
        )

        matching_records = []

        for record in self.activity_history_records:

            incident_number = (
                f"INC-{record['incident_id']:04d}"
            )

            searchable = [
                incident_number,
                record["incident_title"],
                record["activity_type"],
                record["details"],
                record["created_at"]
            ]

            # Keyword filtering
            if keyword:

                found = any(
                    keyword in str(value).casefold()
                    for value in searchable
                )

                if not found:
                    continue

            # Activity type filtering
            if selected_action != "All Activities":

                if record["activity_type"] != selected_action:
                    continue

            matching_records.append(record)

        old_sorting = self.history_table.isSortingEnabled()
        was_blocked = self.history_table.blockSignals(True)
        self.history_table.setUpdatesEnabled(False)
        self.history_table.setSortingEnabled(False)
        try:
            # Display matching records
            self.history_table.setRowCount(
                len(matching_records)
            )

            action_colors = {
                "Created": "#4ADE80",
                "Edited": "#7DD3FC",
                "Status Changed": "#FBBF24",
                "Severity Changed": "#FB923C",
                "Deleted": "#FB7185"
            }

            for row_index, record in enumerate(
                matching_records
            ):

                values = [
                    record["created_at"],
                    f"INC-{record['incident_id']:04d}",
                    record["incident_title"],
                    record["activity_type"],
                    record["details"]
                ]

                for column, value in enumerate(values):

                    item = QTableWidgetItem(
                        str(value)
                    )

                    # Highlight activity type
                    if column == 3:

                        color = action_colors.get(
                            str(value),
                            "#E2E8F0"
                        )

                        item.setForeground(
                            QColor(color)
                        )

                    self.history_table.setItem(
                        row_index,
                        column,
                        item
                    )

            self.history_count_label.setText(
                f"Showing {len(matching_records)} of "
                f"{len(self.activity_history_records)} "
                "activity records"
            )
    
        finally:
            self.history_table.setSortingEnabled(old_sorting)
            self.history_table.setUpdatesEnabled(True)
            self.history_table.blockSignals(was_blocked)

    # ==========================================
    # F9 - THEME SETTINGS PAGE
    # ==========================================

    def build_theme_page(self):

        page, layout = self.make_page(
            "Appearance Settings",
            "Customize the appearance of CyberGuard "
            "and save your preferred theme."
        )

        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            28, 25, 28, 28
        )
        panel_layout.setSpacing(18)

        heading = QLabel("Application Theme")
        heading.setObjectName("sectionTitle")

        panel_layout.addWidget(heading)

        description = QLabel(
            "Choose between Dark Mode and Light Mode. "
            "Your preference will be remembered "
            "when you restart CyberGuard."
        )

        description.setObjectName("pageSubtitle")
        description.setWordWrap(True)

        panel_layout.addWidget(description)

        # Theme selection
        theme_label = QLabel("Select Theme")
        panel_layout.addWidget(theme_label)

        self.theme_mode_input = QComboBox()

        self.theme_mode_input.addItem(
            "Dark Mode - CyberGuard Classic",
            "dark"
        )

        self.theme_mode_input.addItem(
            "Light Mode - Professional",
            "light"
        )

        self.theme_mode_input.setMinimumHeight(42)

        self.theme_mode_input.setCurrentIndex(
            0 if self.current_theme == "dark" else 1
        )

        panel_layout.addWidget(
            self.theme_mode_input
        )

        # Current theme information
        self.theme_current_label = QLabel(
            f"Current Theme: {self.current_theme.title()} Mode"
        )

        self.theme_current_label.setObjectName(
            "themeCurrent"
        )

        panel_layout.addWidget(
            self.theme_current_label
        )

        # Apply selected theme
        apply_button = QPushButton(
            "Apply Theme"
        )

        apply_button.setObjectName(
            "primaryButton"
        )

        apply_button.setMinimumHeight(45)

        apply_button.clicked.connect(
            lambda checked=False: self.apply_theme(
                self.theme_mode_input.currentData()
            )
        )

        panel_layout.addWidget(
            apply_button
        )

        layout.addWidget(panel)

        layout.addStretch()

        return page

    # ==========================================
    # F9 - APPLY AND SAVE THEME
    # ==========================================

    def apply_theme(self, theme):

        if theme not in ("dark", "light"):
            return

        self.current_theme = theme

        # Change entire application stylesheet
        if theme == "dark":
            self.setStyleSheet(STYLE)
        else:
            self.setStyleSheet(LIGHT_STYLE)

        # Update F6 chart appearance
        self.severity_chart.set_dark_mode(
            theme == "dark"
        )

        self.status_chart.set_dark_mode(
            theme == "dark"
        )

        # Update settings page
        self.theme_current_label.setText(
            f"Current Theme: {theme.title()} Mode"
        )

        self.theme_mode_input.setCurrentIndex(
            0 if theme == "dark" else 1
        )

        # Save theme preference
        self.settings.setValue(
            "appearance/theme",
            theme
        )

        self.settings.sync()
    
    # ==========================================
    # F11 - API SETTINGS
    # ==========================================

    def build_api_page(self):

        page, layout = self.make_page(
            "API Settings",
            "Configure the optional OpenAI "
            "connection for AI-assisted triage."
        )

        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            25, 25, 25, 25
        )
        panel_layout.setSpacing(16)

        heading = QLabel("OpenAI Configuration")
        heading.setObjectName("sectionTitle")
        panel_layout.addWidget(heading)

        description = QLabel(
            "Your API key is stored in the Windows "
            "credential store, not in the CyberGuard "
            "database or source code. "
            "All other CyberGuard features work "
            "without an API key."
        )

        description.setWordWrap(True)
        panel_layout.addWidget(description)

        # Connection status
        self.api_status_label = QLabel()
        panel_layout.addWidget(
            self.api_status_label
        )

        # API key input
        key_label = QLabel("OpenAI API Key")
        panel_layout.addWidget(key_label)

        self.api_key_input = QLineEdit()

        self.api_key_input.setPlaceholderText(
            "Paste your API key here"
        )

        self.api_key_input.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        self.api_key_input.setMinimumHeight(42)

        panel_layout.addWidget(
            self.api_key_input
        )

        # Model configuration
        model_label = QLabel("AI Model")
        panel_layout.addWidget(model_label)

        self.api_model_input = QComboBox()

        self.api_model_input.addItems([
            "gpt-6-luna",
            "gpt-4.1-mini"
        ])

        saved_model = str(
            self.settings.value(
                "ai/model",
                "gpt-6-luna"
            )
        )

        if saved_model in (
            "gpt-6-luna",
            "gpt-4.1-mini"
        ):
            self.api_model_input.setCurrentText(
                saved_model
            )

        self.api_model_input.currentTextChanged.connect(
            lambda model: self.settings.setValue(
                "ai/model",
                model
            )
        )

        panel_layout.addWidget(
            self.api_model_input
        )

        # API key management buttons
        buttons = QHBoxLayout()
        buttons.setSpacing(12)

        save_button = QPushButton(
            "Save API Key"
        )
        save_button.setObjectName(
            "primaryButton"
        )
        save_button.clicked.connect(
            self.save_api_settings
        )

        buttons.addWidget(save_button)

        remove_button = QPushButton(
            "Remove API Key"
        )
        remove_button.setObjectName(
            "dangerButton"
        )
        remove_button.clicked.connect(
            self.remove_api_settings
        )

        buttons.addWidget(remove_button)
        buttons.addStretch()

        panel_layout.addLayout(buttons)

        notice = QLabel(
            "API requests may incur usage charges. "
            "The key is not displayed again after "
            "saving. Model selection is saved "
            "automatically."
        )
        notice.setWordWrap(True)
        notice.setObjectName("pageSubtitle")

        panel_layout.addWidget(notice)

        layout.addWidget(panel)
        layout.addStretch()

        self.update_api_status()

        return page

    # ==========================================
    # F11 - API STATUS
    # ==========================================

    def update_api_status(self):

        try:
            has_key = bool(get_api_key())

        except Exception:
            self.api_status_label.setText(
                "Credential store unavailable."
            )
            return

        if has_key:
            self.api_status_label.setText(
                "API Key: Configured"
            )
        else:
            self.api_status_label.setText(
                "API Key: Not Configured"
            )

    # ==========================================
    # F11 - SAVE API KEY
    # ==========================================

    def save_api_settings(self):

        api_key = (
            self.api_key_input.text().strip()
        )

        if not api_key:

            QMessageBox.warning(
                self,
                "Missing API Key",
                "Please enter an API key."
            )
            return

        try:
            save_api_key(api_key)

        except Exception as error:

            QMessageBox.critical(
                self,
                "Credential Storage Error",
                "The API key could not be saved "
                "in the Windows credential store."
            )
            return

        self.api_key_input.clear()
        self.update_api_status()

        QMessageBox.information(
            self,
            "API Key Saved",
            "Your API key was saved successfully. "
            "It will be verified when you make "
            "an AI request."
        )

    # ==========================================
    # F11 - REMOVE API KEY
    # ==========================================

    def remove_api_settings(self):

        confirmation = QMessageBox.question(
            self,
            "Remove API Key",
            "Remove the saved OpenAI API key?",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            remove_api_key()

        except Exception:

            QMessageBox.critical(
                self,
                "Credential Storage Error",
                "Unable to remove the API key."
            )
            return

        self.api_key_input.clear()
        self.update_api_status()

        QMessageBox.information(
            self,
            "API Key Removed",
            "The saved API key has been removed."
        )
    
    # ==========================================
    # F10 - AI-ASSISTED TRIAGE PAGE
    # ==========================================

    def build_ai_page(self):

        page, layout = self.make_page(
            "AI-Assisted Incident Triage",
            "Analyze a reported security incident "
            "and receive optional AI recommendations."
        )

        heading = QLabel("Select a Security Incident")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        self.ai_table = self.make_incident_table()

        self.ai_table.itemSelectionChanged.connect(
            self.on_ai_selection_changed
        )

        layout.addWidget(self.ai_table, 1)

        # Analysis controls
        panel = self.make_panel()

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(
            24, 22, 24, 22
        )
        panel_layout.setSpacing(13)

        self.ai_selected_label = QLabel(
            "Select an incident from the table."
        )

        self.ai_selected_label.setWordWrap(True)
        panel_layout.addWidget(
            self.ai_selected_label
        )

        self.ai_analyze_button = QPushButton(
            "Analyze Incident with AI"
        )

        self.ai_analyze_button.setObjectName(
            "primaryButton"
        )

        self.ai_analyze_button.setEnabled(False)

        self.ai_analyze_button.clicked.connect(
            self.run_ai_triage
        )

        panel_layout.addWidget(
            self.ai_analyze_button
        )

        result_heading = QLabel(
            "AI Assessment"
        )

        result_heading.setObjectName(
            "sectionTitle"
        )

        panel_layout.addWidget(result_heading)

        self.ai_result_box = QTextEdit()
        self.ai_result_box.setReadOnly(True)

        self.ai_result_box.setPlainText(
            "No AI assessment available yet."
        )

        self.ai_result_box.setMinimumHeight(155)

        panel_layout.addWidget(
            self.ai_result_box
        )

        self.ai_apply_button = QPushButton(
            "Apply Suggested Classification"
        )

        self.ai_apply_button.setObjectName(
            "secondaryButton"
        )

        self.ai_apply_button.setEnabled(False)

        self.ai_apply_button.clicked.connect(
            self.apply_ai_suggestion
        )

        panel_layout.addWidget(
            self.ai_apply_button
        )

        notice = QLabel(
            "AI recommendations are advisory. "
            "Nothing is changed in the database "
            "unless you approve it."
        )

        notice.setWordWrap(True)
        notice.setObjectName("pageSubtitle")
        panel_layout.addWidget(notice)

        layout.addWidget(panel)

        return page

    # ==========================================
    # F10 - INCIDENT SELECTION
    # ==========================================

    def on_ai_selection_changed(self):

        if self.ai_busy:
            return

        self.ai_result = None
        self.ai_selected_id = None

        self.ai_apply_button.setEnabled(False)

        self.ai_result_box.setPlainText(
            "No AI assessment available yet."
        )

        rows = (
            self.ai_table
            .selectionModel()
            .selectedRows()
        )

        if not rows:

            self.ai_selected_label.setText(
                "Select an incident from the table."
            )

            self.ai_analyze_button.setEnabled(False)
            return

        row = rows[0].row()

        id_item = self.ai_table.item(row, 0)
        title_item = self.ai_table.item(row, 1)

        if id_item is None or title_item is None:
            self.ai_analyze_button.setEnabled(False)
            return

        try:
            self.ai_selected_id = int(
                id_item.text().replace("INC-", "")
            )

        except ValueError:
            self.ai_analyze_button.setEnabled(False)
            return

        self.ai_selected_label.setText(
            f"Selected: {id_item.text()} - "
            f"{title_item.text()}"
        )

        self.ai_analyze_button.setEnabled(True)

    # ==========================================
    # F10 - START AI ANALYSIS
    # ==========================================

    def run_ai_triage(self):

        if self.ai_busy or self.ai_selected_id is None:
            return

        try:
            api_key = get_api_key()

            if not api_key:

                QMessageBox.warning(
                    self,
                    "API Key Required",
                    "Please configure your own "
                    "API key in F11 API Settings."
                )
                return

            incident = get_incident_by_id(
                self.ai_selected_id
            )

            if incident is None:
                raise ValueError("Incident not found.")

        except Exception:

            QMessageBox.warning(
                self,
                "AI Configuration Error",
                "Unable to load the selected incident "
                "or API credentials."
            )
            return

        confirmation = QMessageBox.question(
            self,
            "Send Incident for AI Analysis",
            "The incident title, category, and "
            "description will be sent to OpenAI.\n\n"
            "Do not send confidential or personal "
            "information without authorization.\n\n"
            "Continue?",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        model = str(
            self.settings.value(
                "ai/model",
                "gpt-6-luna"
            )
        )

        self.ai_busy = True
        self.ai_result = None

        self.ai_analyze_button.setEnabled(False)
        self.ai_apply_button.setEnabled(False)
        self.ai_table.setEnabled(False)

        self.ai_result_box.setPlainText(
            "Analyzing incident...\n"
            "The request is being processed."
        )

        self.ai_worker = TriageWorker(
            api_key=api_key,
            model=model,
            title=incident["title"],
            category=incident["category"],
            description=incident["description"]
        )

        self.ai_worker.result_ready.connect(
            self.display_ai_result
        )

        self.ai_worker.request_failed.connect(
            self.show_ai_error
        )

        self.ai_worker.finished.connect(
            self.finish_ai_request
        )

        self.ai_worker.finished.connect(
            self.ai_worker.deleteLater
        )

        self.ai_worker.start()

    # ==========================================
    # F10 - DISPLAY AI RESULT
    # ==========================================

    def display_ai_result(self, result):

        self.ai_result = result

        actions = result.get(
            "recommended_actions", []
        )

        actions_text = "\n".join(
            f"{index}. {action}"
            for index, action in enumerate(
                actions, start=1
            )
        )

        report = (
            "AI SECURITY ASSESSMENT\n\n"
            f"Suggested Category: "
            f"{result['suggested_category']}\n"
            f"Suggested Severity: "
            f"{result['suggested_severity']}\n\n"
            f"Analysis:\n"
            f"{result['explanation']}\n\n"
            f"Recommended Actions:\n"
            f"{actions_text}"
        )

        self.ai_result_box.setPlainText(report)

        self.ai_apply_button.setEnabled(True)

    # ==========================================
    # F10 - HANDLE API ERROR
    # ==========================================

    def show_ai_error(self, message):

        self.ai_result = None
        self.ai_apply_button.setEnabled(False)

        self.ai_result_box.setPlainText(
            "AI analysis was not completed.\n\n"
            + message
        )

        QMessageBox.warning(
            self,
            "AI Analysis Error",
            message
        )

    # ==========================================
    # F10 - FINISH BACKGROUND REQUEST
    # ==========================================

    def finish_ai_request(self):

        self.ai_busy = False

        self.ai_table.setEnabled(True)

        self.ai_analyze_button.setEnabled(
            self.ai_selected_id is not None
        )

        self.ai_worker = None

    # ==========================================
    # F10 - APPLY AI RECOMMENDATIONS
    # ==========================================

    def apply_ai_suggestion(self):

        if (
            self.ai_result is None
            or self.ai_selected_id is None
            or self.ai_busy
        ):
            return

        suggested_category = self.ai_result[
            "suggested_category"
        ]

        suggested_severity = self.ai_result[
            "suggested_severity"
        ]

        confirmation = QMessageBox.question(
            self,
            "Apply AI Classification",
            "Apply the following AI suggestions?\n\n"
            f"Category: {suggested_category}\n"
            f"Severity: {suggested_severity}\n\n"
            "The incident's other fields "
            "will remain unchanged.",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            incident = get_incident_by_id(
                self.ai_selected_id
            )

            if incident is None:
                raise ValueError("Incident not found.")

            update_incident_details(
                incident_id=self.ai_selected_id,
                title=incident["title"],
                category=suggested_category,
                severity=suggested_severity,
                description=incident["description"],
                reported_by=incident["reported_by"] or "",
                reporting_method=(
                    incident["reporting_method"] or ""
                ),
                reporter_contact=(
                    incident["reporter_contact"] or ""
                )
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Classification Error",
                f"Unable to update incident:\n{error}"
            )
            return

        self.refresh_data()

        QMessageBox.information(
            self,
            "Classification Updated",
            "The AI recommendations were "
            "successfully applied."
        )

    # ==========================================
    # PREVENT CLOSING DURING AI REQUEST
    # ==========================================

    def closeEvent(self, event):

        if self.ai_busy:

            QMessageBox.information(
                self,
                "AI Request in Progress",
                "Please complete the current "
                "AI request before closing CyberGuard."
            )

            event.ignore()
            return

        super().closeEvent(event)

    # ==========================================
    # INCIDENT TABLE
    # ==========================================

    def make_incident_table(self):

        table = QTableWidget()
        table.setColumnCount(7)

        table.setHorizontalHeaderLabels([
            "Incident ID",
            "Title",
            "Category",
            "Severity",
            "Status",
            "Reported By",
            "Created At"
        ])

        table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        table.setAlternatingRowColors(True)
        table.setShowGrid(False)

        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(42)

        table.setMinimumHeight(240)

        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        table.horizontalHeader().setDefaultSectionSize(130)

        table.horizontalHeader().setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch
        )

        return table

    def fill_table(self, table, incidents):
        # Avoid quadratic ResizeToContents work and repeated visible repaints.
        old_sorting = table.isSortingEnabled()
        was_blocked = table.blockSignals(True)
        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)
        try:
            table.setRowCount(len(incidents))
            for row_index, incident in enumerate(incidents):
                values = [
                    f"INC-{incident['id']:04d}",
                    incident["title"], incident["category"],
                    incident["severity"], incident["status"],
                    incident["reported_by"] or "", incident["created_at"]
                ]
                for column, value in enumerate(values):
                    cell = QTableWidgetItem(str(value))
                    if column == 3:
                        cell.setForeground(QColor(
                            SEVERITY_COLORS.get(str(value), "#E5E7EB")
                        ))
                    table.setItem(row_index, column, cell)
        finally:
            table.setSortingEnabled(old_sorting)
            table.setUpdatesEnabled(True)
            table.blockSignals(was_blocked)

    # ==========================================
    # DATABASE AND DASHBOARD
    # ==========================================

    def refresh_data(self):
        """Refresh only the visible page; other pages load when visited."""
        try:
            incidents = list(get_all_incidents())
            self.all_incidents = incidents
            page = self.pages.currentIndex()

            if page == 0:  # Dashboard
                self.total_value.setText(str(len(incidents)))
                self.open_value.setText(str(sum(
                    item["status"] in ("Open", "Investigating")
                    for item in incidents
                )))
                self.critical_value.setText(str(sum(
                    item["severity"] == "Critical" for item in incidents
                )))
                self.resolved_value.setText(str(sum(
                    item["status"] in ("Resolved", "Closed")
                    for item in incidents
                )))
                self.fill_table(self.recent_table, incidents[:5])

            elif page == 2:  # Manage Incidents
                self.fill_table(self.incident_table, incidents)

            elif page == 3:  # Status Tracking
                self.fill_table(self.status_table, incidents)
                self.status_table.clearSelection()
                self.selected_incident_label.setText(
                    "Please select an incident from the table."
                )
                self.status_button.setEnabled(False)

            elif page == 4:  # Severity Classification
                severity_priority = {name: i for i, name in enumerate(
                    reversed(SEVERITY_LEVELS)
                )}
                status_priority = {name: i for i, name in enumerate(
                    INCIDENT_STATUSES
                )}
                prioritized = sorted(incidents, key=lambda item: (
                    severity_priority.get(item["severity"], 4),
                    status_priority.get(item["status"], 4),
                    -int(item["id"])
                ))
                self.fill_table(self.severity_table, prioritized)
                self.severity_table.clearSelection()
                self.selected_severity_label.setText(
                    "Please select an incident from the table."
                )
                self.severity_button.setEnabled(False)

            elif page == 5:  # Search
                self.apply_search_filters()

            elif page == 6:  # Analytics
                self.refresh_analytics(incidents)

            elif page == 7:  # CSV Export
                self.apply_search_filters(update_table=False)
                self.refresh_export_preview()

            elif page == 8:  # Activity History
                self.refresh_activity_history()

            elif page == 10 and not self.ai_busy:  # AI Triage
                # Don't erase a completed assessment merely by returning here.
                self.fill_table(self.ai_table, incidents)
                if self.ai_selected_id is not None:
                    for row in range(self.ai_table.rowCount()):
                        id_item = self.ai_table.item(row, 0)
                        if id_item and id_item.text() == (
                            f"INC-{self.ai_selected_id:04d}"
                        ):
                            was_blocked = self.ai_table.blockSignals(True)
                            self.ai_table.selectRow(row)
                            self.ai_table.blockSignals(was_blocked)
                            break

        except Exception as error:
            QMessageBox.critical(
                self, "Database Error",
                f"Unable to load incidents:\n{error}"
            )

    # ==========================================
    # SAVE INCIDENT
    # ==========================================

    def save_incident(self):

        title = self.title_input.text().strip()

        description = (
            self.description_input
            .toPlainText()
            .strip()
        )

        if not title or not description:

            QMessageBox.warning(
                self,
                "Missing Information",
                "Incident title and description "
                "are required."
            )

            return

        try:

            incident_id = create_incident_with_evidence(
                title=title,
                category=self.category_input.currentText(),
                severity=self.report_severity_input.currentText(),
                description=description,
                reported_by=self.reporter_input.text().strip(),
                reporting_method=self.method_input.currentText(),
                reporter_contact=self.contact_input.text().strip(),
                evidence_files=self.pending_evidence_files
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Database Error",
                f"Unable to save incident:\n{error}"
            )

            return

        QMessageBox.information(
            self,
            "Incident Saved",
            f"Incident INC-{incident_id:04d} "
            "was successfully recorded."
        )

        # Clear form
        self.title_input.clear()
        self.description_input.clear()
        self.reporter_input.clear()
        self.contact_input.clear()

        self.category_input.setCurrentIndex(0)
        self.report_severity_input.setCurrentIndex(0)
        self.method_input.setCurrentIndex(0)
        self.pending_evidence_files.clear()
        self.evidence_list.clear()

        # Navigate to F2
        self.show_page(2)


# ==============================================
# PROFESSIONAL DARK THEME
# ==============================================

STYLE = """
QMainWindow,
QWidget#root,
QWidget#page,
QStackedWidget#pages,
QScrollArea#contentScroll {
    background: #0B1220;
}

QLabel {
    color: #E2E8F0;
    font-size: 14px;
}

QFrame#sidebar {
    background: #111C2C;
    border-right: 1px solid #27364A;
}

QLabel#brand {
    color: #38BDF8;
    font-size: 24px;
    font-weight: 800;
}

QLabel#brandSubtitle {
    color: #7990A8;
    font-size: 10px;
    font-weight: 700;
}

QLabel#sidebarFooter {
    color: #5EEAD4;
    font-size: 11px;
    padding-top: 10px;
}

QLabel#sectionLabel {
    color: #72859E;
    font-size: 11px;
    font-weight: 700;
    padding: 5px 8px;
}

QPushButton#navButton {
    text-align: left;
    background: transparent;
    color: #A8B8CC;
    border: none;
    border-radius: 8px;
    padding: 11px 13px;
    font-size: 13px;
}

QPushButton#navButton:hover {
    background: #1D304B;
    color: white;
}

QPushButton#navButton[active="true"] {
    background: #174270;
    color: #7DD3FC;
    font-weight: 700;
    border-left: 3px solid #38BDF8;
}

QLabel#pageTitle {
    color: #F8FAFC;
    font-size: 27px;
    font-weight: 800;
}

QLabel#pageSubtitle {
    color: #91A3BA;
    font-size: 13px;
}

QLabel#sectionTitle {
    color: #F1F5F9;
    font-size: 17px;
    font-weight: 700;
}

QFrame#panel,
QFrame#metricCard {
    background: #172235;
    border: 1px solid #293A51;
    border-radius: 12px;
}

QLabel#metricCaption {
    color: #96ABC1;
    font-size: 11px;
    font-weight: 700;
}

QLabel#metricValue {
    color: #F8FAFC;
    font-size: 27px;
    font-weight: 800;
}

QLineEdit,
QComboBox,
QTextEdit {
    background: #202D42;
    color: #F8FAFC;
    border: 1px solid #38506C;
    border-radius: 7px;
    padding: 9px;
    font-size: 13px;
}

QLineEdit:focus,
QComboBox:focus,
QTextEdit:focus {
    border-color: #38BDF8;
}

QComboBox QAbstractItemView {
    background: #202D42;
    color: #F8FAFC;
    selection-background-color: #2563EB;
}

QPushButton#primaryButton {
    background: #2563EB;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 11px 19px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#primaryButton:hover {
    background: #1D4ED8;
}

QPushButton#secondaryButton {
    background: #1E3049;
    color: #DBEAFE;
    border: 1px solid #3E5878;
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
}

QPushButton#secondaryButton:hover {
    background: #284568;
}

QTableWidget {
    background: #172235;
    alternate-background-color: #1C2A3E;
    color: #E2E8F0;
    border: 1px solid #293A51;
    border-radius: 9px;
    selection-background-color: #24548A;
    selection-color: white;
    gridline-color: #293A51;
}

QHeaderView::section {
    background: #24354C;
    color: #DDE8F5;
    padding: 10px 8px;
    border: none;
    font-size: 12px;
    font-weight: 700;
}

QScrollBar:vertical {
    width: 9px;
    background: #111C2C;
}

QScrollBar::handle:vertical {
    background: #3B526C;
    border-radius: 4px;
    min-height: 25px;
}

QScrollBar:horizontal {
    height: 9px;
    background: #111C2C;
}

QScrollBar::handle:horizontal {
    background: #3B526C;
    border-radius: 4px;
    min-width: 25px;
}

/* Edit dialog background */

QDialog {
    background-color: #0B1220;
}

/* Delete Incident button */

QPushButton#dangerButton {
    background-color: #7F1D1D;
    color: #FEE2E2;
    border: 1px solid #B91C1C;
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#dangerButton:hover {
    background-color: #991B1B;
}

QPushButton#dangerButton:pressed {
    background-color: #7F1D1D;
}

/* ========================================
   F6 - SECURITY ANALYTICS
======================================== */

QWidget#analyticsContent {
    background-color: #0B1220;
}

QFrame#analyticsPanel {
    background-color: #172235;
    border: 1px solid #293A51;
    border-radius: 12px;
}

QLabel#analyticsTotal {
    color: #38BDF8;
    font-size: 16px;
    font-weight: 700;
}

/* Category bar chart */

QProgressBar#analyticsBar {
    background-color: #24354C;
    border: none;
    border-radius: 6px;
    text-align: center;
}

QProgressBar#analyticsBar::chunk {
    background-color: #38BDF8;
    border-radius: 6px;
}
"""

# ==============================================
# F9 - PROFESSIONAL LIGHT THEME
# ==============================================

LIGHT_STYLE = """
QMainWindow,
QWidget#root,
QWidget#page,
QStackedWidget#pages,
QScrollArea#contentScroll,
QWidget#analyticsContent,
QDialog,
QMessageBox {
    background: #F3F6FB;
}

QLabel {
    color: #1E293B;
    font-size: 14px;
}

/* Sidebar */

QFrame#sidebar {
    background: #FFFFFF;
    border-right: 1px solid #DCE4EF;
}

QLabel#brand {
    color: #2563EB;
    font-size: 24px;
    font-weight: 800;
}

QLabel#brandSubtitle {
    color: #64748B;
    font-size: 10px;
    font-weight: 700;
}

QLabel#sectionLabel {
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
    padding: 5px 8px;
}

QLabel#sidebarFooter {
    color: #059669;
    font-size: 11px;
    padding-top: 10px;
}

QPushButton#navButton {
    text-align: left;
    background: transparent;
    color: #475569;
    border: none;
    border-radius: 8px;
    padding: 11px 13px;
    font-size: 13px;
}

QPushButton#navButton:hover {
    background: #EFF6FF;
    color: #1D4ED8;
}

QPushButton#navButton[active="true"] {
    background: #DBEAFE;
    color: #1D4ED8;
    font-weight: 700;
    border-left: 3px solid #2563EB;
}

/* Page headings */

QLabel#pageTitle {
    color: #0F172A;
    font-size: 27px;
    font-weight: 800;
}

QLabel#pageSubtitle {
    color: #64748B;
    font-size: 13px;
}

QLabel#sectionTitle {
    color: #0F172A;
    font-size: 17px;
    font-weight: 700;
}

/* Panels and statistic cards */

QFrame#panel,
QFrame#metricCard,
QFrame#analyticsPanel {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}

QLabel#metricCaption {
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
}

QLabel#metricValue {
    color: #0F172A;
    font-size: 27px;
    font-weight: 800;
}

QLabel#analyticsTotal {
    color: #2563EB;
    font-size: 16px;
    font-weight: 700;
}

QLabel#themeCurrent {
    color: #2563EB;
    font-size: 14px;
    font-weight: 700;
}

/* Input controls */

QLineEdit,
QComboBox,
QTextEdit {
    background: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 9px;
    font-size: 13px;
}

QLineEdit:focus,
QComboBox:focus,
QTextEdit:focus {
    border-color: #2563EB;
}

QComboBox QAbstractItemView {
    background: #FFFFFF;
    color: #0F172A;
    selection-background-color: #DBEAFE;
    selection-color: #1D4ED8;
}

/* Primary buttons */

QPushButton#primaryButton {
    background: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 11px 19px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#primaryButton:hover {
    background: #1D4ED8;
}

QPushButton#primaryButton:disabled {
    background: #CBD5E1;
    color: #64748B;
}

/* Secondary buttons */

QPushButton#secondaryButton {
    background: #FFFFFF;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
}

QPushButton#secondaryButton:hover {
    background: #F1F5F9;
}

/* Delete button */

QPushButton#dangerButton {
    background: #FEE2E2;
    color: #B91C1C;
    border: 1px solid #FECACA;
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#dangerButton:hover {
    background: #FECACA;
}

/* Incident tables */

QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F8FAFC;
    color: #1E293B;
    border: 1px solid #E2E8F0;
    border-radius: 9px;
    selection-background-color: #DBEAFE;
    selection-color: #1D4ED8;
    gridline-color: #E2E8F0;
}

QHeaderView::section {
    background: #EFF3F8;
    color: #334155;
    padding: 10px 8px;
    border: none;
    font-size: 12px;
    font-weight: 700;
}

/* Analytics category chart */

QProgressBar#analyticsBar {
    background: #E2E8F0;
    border: none;
    border-radius: 6px;
}

QProgressBar#analyticsBar::chunk {
    background: #2563EB;
    border-radius: 6px;
}

/* Scrollbars */

QScrollBar:vertical {
    width: 9px;
    background: #F3F6FB;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 4px;
    min-height: 25px;
}

QScrollBar:horizontal {
    height: 9px;
    background: #F3F6FB;
}

QScrollBar::handle:horizontal {
    background: #CBD5E1;
    border-radius: 4px;
    min-width: 25px;
}
"""


# ==============================================
# APPLICATION ENTRY POINT
# ==============================================

if __name__ == "__main__":

    initialize_database()
    initialize_activity_history()

    app = QApplication(sys.argv)

    # Set CyberGuard application icon
    app.setWindowIcon(
        QIcon(resource_path("cyberguard.png"))
    )

    window = CyberGuardWindow()
    window.showMaximized()

    sys.exit(app.exec())