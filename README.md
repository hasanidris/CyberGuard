<div align="center">

<img src="cyberguard.png" alt="CyberGuard logo" width="210" />

# CyberGuard

### Desktop Security Incident Management System

**An offline-first desktop application for recording, managing, investigating, and analyzing cybersecurity incidents — with optional AI-assisted triage.**

**Python** · **PySide6** · **SQLite** · **OpenAI API (optional)**

**Central State University · Department of Computer Science**  
**CPS 4420 — Software Engineering · Fall 2026**

</div>

---

## Overview

CyberGuard is a desktop security incident management application developed as a Software Engineering final project. It gives an IT team a central place to document reported incidents, maintain investigation status and severity, search records, review operational analytics, and export reports.

Core incident-management features work **locally without internet access or an OpenAI API key**. When configured, the optional AI-assisted triage feature can suggest a category, severity, explanation, and recommended response actions. A user must review and approve any AI classification before it is applied to an incident.

CyberGuard is an **educational incident-management tool**, not an antivirus engine, intrusion detection system, or production-ready security operations platform. It records and organizes incidents supplied by users; it does not autonomously detect threats.

## Features

| Module | Functionality |
| --- | --- |
| **Dashboard** | Incident totals, open/investigating and resolved/closed counts, critical-incident count, and recent incidents. |
| **F1 — Report Incident** | Record title, category, severity, reporter information, reporting method, and description. Attach supporting evidence during submission. |
| **F2 — Manage Incidents** | Review, edit, and delete incidents; view and open previously attached evidence. |
| **F3 — Status Tracking** | Update incident status: Open, Investigating, Resolved, or Closed. |
| **F4 — Severity Classification** | Update severity (Low, Medium, High, Critical) and review prioritized incidents. |
| **F5 — Search & Filtering** | Search by keyword and filter by category, severity, and status. |
| **F6 — Security Analytics** | Visualize incident distributions by severity, status, and category. |
| **F7 — CSV Report Export** | Export all incidents or the selected filtered results to CSV. |
| **F8 — Activity History** | Review logged incident creations, edits, status and severity changes, and deletions. |
| **F9 — Theme Settings** | Switch between dark and light appearance; preference is saved. |
| **F10 — AI-Assisted Triage** | Request optional AI suggestions and apply a suggested classification only after confirmation. |
| **F11 — API Settings** | Configure and remove an optional OpenAI API key and select the AI model. |

### Evidence attachments

Evidence upload is built **directly into F1 — Report Incident**; there is no separate evidence module or sidebar page.

- Supported formats: **PNG, JPG, JPEG, WEBP, PDF, TXT, LOG, CSV, JSON**.
- Maximum **5 evidence files** per newly submitted incident.
- Maximum **10 MiB (10 × 1,024 × 1,024 bytes)** per file.
- A copy of each file is stored in CyberGuard's local application-data folder; SQLite stores the relationship between the incident and its evidence.
- To inspect saved evidence, open **F2 → Manage Incidents**, select an incident, and choose **Edit Incident**.

> **Security note:** File-type and size restrictions are not malware scanning. Only open evidence files from trusted sources, and do not attach sensitive information unless authorized.

## Technology stack

| Component | Technology |
| --- | --- |
| Language | Python |
| Desktop interface | Qt for Python (**PySide6**) |
| Database | **SQLite** (`sqlite3`, Python standard library) |
| AI-assisted triage | **OpenAI API** via the `openai` Python package |
| Credential storage | **keyring** (operating-system credential backend) |
| AI data validation | **Pydantic** (used by the AI service) |
| Application settings | **QSettings** |
| Windows executable packaging | **PyInstaller** |

AI integration requires a working internet connection, an API key, access to the selected model, and any applicable API billing. It is not required for ordinary incident management.

## Project structure

```text
CyberGuard/
├── main.py             # PySide6 GUI and application workflows
├── database.py         # SQLite schema, incidents, audit history and evidence
├── ai_service.py       # Optional OpenAI integration and key management
├── requirements.txt    # Python dependencies (include this in your repository)
├── cyberguard.png      # Application logo used by the GUI
├── cyberguard.ico      # Windows executable icon
└── README.md           # This documentation
```

Generated directories such as `.venv/`, `build/`, `dist/`, and `__pycache__/` are not source files. Do not commit personal incident databases, evidence, API keys, or credentials to GitHub.

## Getting started

### Prerequisites

- **Recommended and tested Windows interpreter: standard 64-bit Python 3.13 (CPython, not free-threaded).** Other Python versions may work if supported by the selected PySide6 release, but the project was tested using standard Python 3.13.
- Windows for the packaged `.exe`, or a Linux desktop environment for running the Python source.
- The project files listed above, including `ai_service.py` and the logo file.

### Important: select Python 3.13 before installing PySide6 (Windows / Visual Studio 2022)

If using **Visual Studio 2022** to run the Python source:

1. Open **View → Other Windows → Python Environments** (menu names may vary slightly).
2. Select the installed **Python 3.13 (64-bit, standard)** interpreter. If it is not listed, use **Add Environment** to add the existing Python 3.13 installation, or install Python 3.13 first.
3. Ensure the CyberGuard project uses that interpreter, **then create a fresh `.venv` from Python 3.13** and install the dependencies inside it. Simply changing the Visual Studio selection does **not** convert an existing virtual environment made with another Python version.
4. If `pip install -r requirements.txt` reports `No matching distribution found for PySide6`, check the interpreter version, architecture, and whether it is a free-threaded build before assuming that the package is missing.

**Why:** The developer reproduced and resolved this dependency-installation error by choosing the compatible Python 3.13 environment in Visual Studio. PySide6 is **not exclusive to Python 3.13**; compatible Python versions and platforms can also install it.

### Windows — run from source

Open **PowerShell** in the repository folder:

```powershell
# Use the standard 64-bit Python 3.13 installation explicitly.
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

If `.venv` was previously created with an incompatible interpreter, rename it to `.venv_old` (or remove it **only if you do not need that environment**) and then run the commands above to create a fresh one. The `.venv` directory contains installed packages, **not** CyberGuard's incident database or evidence files.

To see the installed Python interpreters on Windows, run `py -0p`. To verify the version selected in the virtual environment, run `.\.venv\Scripts\python.exe -VV`.

Alternatively, use the prebuilt `CyberGuard.exe` if the project distribution includes a Windows executable. Running the packaged executable does **not** require a separate Python installation.

### Fedora Linux — run from source

Install Python tools if needed:

```bash
sudo dnf install python3 python3-pip
```

Open a terminal in the repository folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

If `python3 -m venv` is unavailable, install the relevant virtual-environment support provided by your Fedora Python installation. Additional Qt system libraries may be needed depending on the distribution and desktop environment.

**Linux note:** A Windows `.exe` is not a native Linux executable. Linux users should run the source as above or build a separate Linux binary on Linux. The optional API-key feature also needs an available `keyring` backend (for example, a desktop Secret Service or KWallet service); the incident-management features do not depend on the AI key.

### Ubuntu / Debian — run from source

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Run these commands from the extracted CyberGuard project directory after installing the system packages.

### If `requirements.txt` is not yet present

Install the project's direct Python dependencies inside its virtual environment:

```bash
python -m pip install PySide6 openai keyring pydantic
```

For reproducible releases, commit a tested `requirements.txt` with compatible, preferably pinned dependency versions.

## How to use CyberGuard

1. **Create an incident:** Open **F1 — Report Incident** and enter a title, category, severity, description, and optional reporter details.
2. **Attach evidence (optional):** Select **+ Attach Evidence**, choose one or more supported files, and submit the incident with **Save Incident**.
3. **Manage the record:** Open **F2 — Manage Incidents** to edit or delete the incident. The edit dialog also lists its saved evidence.
4. **Track progress:** Use **F3** to change investigation status and **F4** to update severity.
5. **Find and analyze:** Use **F5** for search/filtering and **F6** for visual summaries.
6. **Export:** Use **F7** to save a CSV report; use **F8** to review the activity history.
7. **Optional AI assistance:** Enter your own API key under **F11**, select an incident in **F10**, review the AI assessment, and explicitly confirm any proposed classification changes.

### Example test incident

| Field | Example |
| --- | --- |
| Title | Unauthorized Access to Administrative Portal |
| Category | Unauthorized Access |
| Severity | Critical |
| Status at creation | Open |
| Description | Multiple unsuccessful login attempts followed by a suspicious successful administrator login. |
| Evidence | A **simulated** security-monitoring screenshot, if available |

This example uses fictional information. Do not present simulated evidence as a real security incident.

## Local data and privacy

CyberGuard stores incident records locally using SQLite. Evidence files are copied to a separate local folder. The source code and packaged executable **do not include** a user's incident database, uploaded evidence, or saved API key.

Current storage paths:

| System | Database | Evidence directory |
| --- | --- | --- |
| **Windows** | `%LOCALAPPDATA%\CyberGuard\cyberguard.db` | `%LOCALAPPDATA%\CyberGuard\evidence\` |
| **Linux** (when `LOCALAPPDATA` is unset) | `~/CyberGuard/cyberguard.db` | `~/CyberGuard/evidence/` |

On Linux, the current storage directory may coincide with a source checkout located at `~/CyberGuard`. **Take extra care not to commit the database or evidence folder.** Back up the whole CyberGuard data directory to preserve both incident data and its linked evidence. Deleting or rebuilding `dist/` does not remove this application data.

**AI privacy:** When an AI request is initiated and confirmed, CyberGuard sends the selected incident's **title, category, and description** to the OpenAI API. Reporter fields and evidence files are not included in the request made by the current application code. Review the incident description before submitting it; it may itself contain sensitive information.

API keys are handled through the operating system's credential-store backend using `keyring`, rather than being stored in SQLite. Do not hardcode keys, commit secrets, or share an administrator's API key with testers.

## Building a Windows executable

On Windows, from the project root and with dependencies installed:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --clean --noconfirm --name CyberGuard --icon "cyberguard.ico" --add-data "cyberguard.png;." main.py
```

The resulting application is generated at:

```text
dist\CyberGuard.exe
```

The `--icon` option sets the Windows executable icon; `--add-data` bundles the PNG used by the running GUI. PyInstaller does not create Linux binaries from Windows builds; package separately on the target operating system.

## Testing and quality improvements

The project was reviewed through manual functional testing and external feedback. Feedback informed several improvements:

- **Severity selection bug fixed:** The Report Incident form and Severity Classification page now use distinct UI controls, preventing a selected `Critical` incident from being saved with another page's severity.
- **Consistent selection values:** Category, severity, and status choices are centralized.
- **Table performance:** `ResizeToContents` was replaced with interactive sizing; unnecessary rendering, sorting, and off-screen page refreshes were reduced.
- **Incident evidence:** Users can attach supported files when creating an incident, and access saved evidence later in Manage Incidents.

Recommended regression checks after a change:

- Create a **Critical** incident and verify its stored severity.
- Attach a PNG and confirm that it opens after restarting the application.
- Edit an incident and confirm the activity history records the appropriate changes.
- Confirm search filters, CSV export, and theme preference still work.
- Test incident lists with increasing record counts and measure load time on the target machine.

These checks are suggestions for verification; this repository does not claim a complete automated test suite or published benchmark results.

## Current limitations

- CyberGuard is a **local, single-user desktop application**. It does not currently provide user authentication, role-based access control, or a shared multi-user server.
- Incident information and evidence are **not encrypted at rest by CyberGuard**; disk-access controls and device encryption depend on the host system.
- The four incident statuses can be selected directly; a strict status-transition policy is not currently enforced.
- SQLite timestamps are generated in UTC and may be displayed without local-time conversion.
- Linux desktop integration, Qt runtime dependencies, and credential-store availability vary by environment.
- AI output may be incorrect. Human review is required before applying suggestions.
- The Windows `.exe` is not a signed installer; distribution and trust warnings depend on local Windows security settings.

## Academic information

**Project:** CyberGuard — Desktop Security Incident Management System  
**Student developer:** Hasan IDRIS  
**Course:** CPS 4420 — Software Engineering  
**Instructor:** Dr. Deng Cao  
**Institution:** Central State University, Department of Computer Science  
**Term:** Fall 2026

The project was developed for academic assessment and refined using external tester feedback. Test screenshots and sample incidents should be clearly marked as simulated.

## Copyright and License

**Copyright © 2026 Hasan IDRIS. All Rights Reserved.**

CyberGuard is an academic software project developed by Hasan IDRIS for **CPS 4420 — Software Engineering** at **Central State University**.

The original source code, project documentation, original application branding, and other original materials authored for CyberGuard are protected by copyright, to the extent owned by the author.

**No open-source software license is granted for this repository.** Unless prior written permission is obtained from the copyright holder, no permission is granted to reproduce, modify, redistribute, sublicense, or commercially exploit the original CyberGuard materials, except as permitted by applicable law or GitHub's Terms of Service.

This repository is publicly accessible for **academic review, demonstration, and portfolio presentation**. Its public availability does **not** place the original project materials in the public domain or authorize unrestricted reuse. GitHub users may still view and fork the repository through functionality permitted by GitHub's Terms of Service.

**Third-party components:** Python, Qt for Python (PySide6), SQLite, the OpenAI SDK/API, and other dependencies or services retain their own respective copyright status, licenses, and terms. This notice applies only to original CyberGuard materials and does not claim ownership of third-party technologies.

For permission or licensing inquiries, please contact the project author through the GitHub repository.
