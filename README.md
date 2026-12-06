<div align="center">

  <!-- Logo -->
  <img src="frontend/static/logo.png" alt="PrinceForm Logo" width="120" height="120" />

  # 📋 PrinceForm

  <p align="center">
    <strong>The Next-Gen, No-Code Form Builder with Real-Time Institutional Validation & Live Google Sheets Sync</strong>
  </p>

  <p align="center">
    Created & Maintained with ❤️ by <strong><a href="https://github.com/PrinceSanchela">Prince Sanchela</a></strong>
  </p>

  <!-- Badges -->
  [![Author: Prince Sanchela](https://img.shields.io/badge/Author-Prince%20Sanchela-0077ff.svg?style=flat&logo=github)](https://github.com/PrinceSanchela)
  [![Python Version](https://img.shields.io/badge/python-3.8%20%7C%203.9%20%7C%203.10%20%7C%203.11-blue.svg)](https://www.python.org/)
  [![FastAPI](https://img.shields.io/badge/FastAPI-0.95.0+-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com/)
  [![MongoDB](https://img.shields.io/badge/MongoDB-4.4+-4ea94b.svg?style=flat&logo=mongodb)](https://www.mongodb.com/)
  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
  [![Version](https://img.shields.io/badge/version-3.5-indigo.svg)](#)

</div>

---

<!-- Banner -->
## 🖼️ Banner

<div align="center">
  <img src="frontend/static/princeform_banner.png" alt="PrinceForm Official Cover Poster Banner" width="100%" />
</div>

> **Live Platform URL**: [https://princeform.onrender.com](https://princeform.onrender.com)

---

<!-- Introduction -->
## 📌 Introduction

**PrinceForm** is a high-performance, open-source drag-and-drop web form builder engineered to eliminate junk form responses, invalid phone numbers, and unauthorized email submissions. Built with an ultra-responsive split-screen SaaS interface, PrinceForm empowers non-technical users to build production-grade forms with **1-Click No-Code Validation Presets** and stream responses live to Google Sheets without writing a single line of code or exposing API write credentials.

---

<!-- Problem -->
## ⚠️ Problem

Standard form builders (e.g. standard Google Forms, Microsoft Forms) suffer from several critical shortcomings:
1. **Junk & Unverified Submissions**: Respondents submit invalid phone numbers (`9876`), fake roll numbers, or personal Gmail accounts (`student@gmail.com`) instead of institutional credentials.
2. **Complex Regex Intimidation**: Normal form creators are non-technical and get intimidated when asked to write complex Regular Expressions (`^[upi]\d{2}[a-zA-Z]{2}\d{3}$`).
3. **Data Security & Privacy Vulnerabilities**: Syncing forms with cloud spreadsheets often requires giving third-party services full read/write access to Google Drive accounts.
4. **Excel Data Corruption**: Exporting numerical student roll numbers or phone numbers to CSV strips leading zeros (`050` → `50`) or converts numbers into scientific notation (`9.87E+09`).
5. **Mobile Unresponsiveness**: Complex builder dashboards break on mobile screens, creating a poor user experience.

---

<!-- Solution -->
## 💡 Solution

PrinceForm solves every single one of these problems out of the box:
- **1-Click No-Code Presets**: Form creators never write regex. They simply select pre-configured rules (e.g. *Indian Mobile Number*, *Student Roll Number*, *Official SVNIT Email*) from a 1-click dropdown menu.
- **Institutional Validation Engine**: Enforces exact institutional formats in real time (e.g. degree level `u`/`p`/`i`, 2-digit admission year `25`, branch code `ev`, and 3-digit student roll `050`).
- **Zero-Trust Google Sheets Sync**: Uses a secure tokenized `=IMPORTDATA("...")` formula that streams responses directly to Google Sheets in real time **without requiring Google account OAuth access**.
- **Excel-Safe CSV Exporting**: Encapsulates numbers using `=TEXT()` formulas (`="050"`) to prevent scientific notation conversion and preserve leading zeros.
- **Fully Responsive Architecture**: Desktop-optimized builder panels alongside mobile-first responder wizards.

---

<!-- Features -->
## ✨ Features

### 🧩 1-Click Validation Presets (No-Code)
- **Indian Mobile Number**: Enforces 10-digit format starting with `6`, `7`, `8`, or `9`.
- **University Roll Number (`u25ev050`)**: Validates degree level (`u`/`p`/`i`), admission year (`25`), branch code (`ev`), and 3-digit student roll (`050`).
- **Official SVNIT Email (`u25ev050@eced.svnit.ac.in`)**: Restricts submissions to verified institute subdomains.
- **Custom Regex Engine**: Optional pattern builder for advanced custom rules (e.g. `^[A-Z]{3}-\d{4}$`).

### 📊 Real-Time Google Sheets Live Sync
- Generate token-protected `=IMPORTDATA("...")` links in one click.
- Automatic updates in Google Sheets whenever a new respondent submits.

### 🛠️ Interactive Drag-and-Drop Form Builder
- Multi-page form creation with live phone preview bezel and **manual drag-to-resize sidebars** (with double-click reset and persistent widths).
- **Rich Question Types**: Short Text, Paragraph, Number, Multiple Choice, Checkboxes, Dropdown, Date, File Upload, Rating, **Linear Scale** (`0–1` to `2–10` with custom endpoint labels), and **Multiple Choice Grid** (Rows × Columns matrix).
- **Helper Text / Descriptions**: Optional per-question helper text and section headers.
- Custom branding (Logo, Banner, Color Themes, Fonts, Watermarks).

### 🔀 Conditional Section Branching & Progress Bar
- **Go to Section Based on Answer**: Route Multiple Choice or Dropdown answers dynamically to specific pages or immediate submission.
- **After-Page Transitions**: Configure default next-page routing at the end of any section.
- **History-Aware Back Navigation & Skipped-Section Validation**: Back button returns to the exact previous section visited, and required fields on skipped branches never block submission.
- **Multi-Page Progress Bar**: Toggleable live section progress bar (`Section X of Y` + percentage) in the responder view.

### 🔒 Enterprise-Grade Security
- SHA-256 OTP hashing for authentication & password recovery.
- OWASP Security Headers (CSP, HSTS, X-Frame-Options).
- Account lockout defense against brute-force attacks.

---

<!-- Screenshots -->
## 📸 Screenshots

| Page / Component | Visual Description |
| :--- | :--- |
| **Landing Page** | Ultra-modern dark mode landing page with interactive live validation demo |
| **Form Builder** | Dual-column workspace with toolbox sidebar and live smartphone preview bezel |
| **Responder Wizard** | Clean, multi-step student responder wizard with instant error feedback |
| **Google Sheets Sync** | Real-time stream dashboard with 1-click `=IMPORTDATA(...)` formula generator |

*(Screenshots can be viewed live at [https://princeform.onrender.com](https://princeform.onrender.com))*

---

<!-- Demo GIF -->
## 🎥 Demo GIF

```
┌────────────────────────────────────────────────────────────────────────┐
│  ▶ INTERACTIVE DEMO                                                    │
│  Try the live validation engine without installing:                   │
│  👉 https://princeform.onrender.com/#demo                              │
└────────────────────────────────────────────────────────────────────────┘
```

---

<!-- Installation -->
## 🚀 Installation

### Prerequisites
- **Python**: `3.8+`
- **MongoDB**: `4.4+` (Local or MongoDB Atlas)

### Step-by-Step Setup

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/PrinceSanchela/PrinceForm.git
   cd PrinceForm
   ```

2. **Environment Configuration**:
   Create a `.env` file in the root directory:
   ```bash
   cp .env.example .env
   ```

   Configure your environment variables:
   ```env
   PORT=5000
   ENV=development
   MONGODB_URL=mongodb://localhost:27017
   DATABASE_NAME=prince_form_db
   ALLOWED_ORIGINS=http://localhost:5000
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=your-email@gmail.com
   SMTP_PASSWORD=your-app-password
   SMTP_FROM_NAME=Prince Form
   ```

3. **Start the Application**:
   Run the automated bootstrap runner (creates `.venv`, installs dependencies, and launches Uvicorn):
   ```bash
   python run.py
   ```

4. **Access PrinceForm**:
   Open [http://localhost:5000](http://localhost:5000) in your web browser.

---

<!-- Usage -->
## 📖 Usage

### 1. Build a Form
1. Log in to your dashboard at `/login`.
2. Click **"Create New Form"** to launch the drag-and-drop workspace (drag the sidebar edges to resize the Elements or Live Preview panels).
3. Add fields (Text, Paragraph, Multiple Choice, Checkboxes, Dropdown, Linear Scale, Multiple Choice Grid, Rating, File Upload).
4. Configure **1-Click Validation Presets**, **Conditional Section Branching** (per-option or after-page routing), and **Show Progress Bar** in Form Settings.

### 2. Share Responder Link
1. Click **"Publish & Share"**.
2. Copy the public link (`https://princeform.onrender.com/form/YOUR_FORM_ID`).
3. Respondents fill out the form with real-time error checking.

### 3. Connect Live to Google Sheets
1. Navigate to the **Responses** tab in your dashboard.
2. Click **"Link to Google Sheets"**.
3. Paste the generated `=IMPORTDATA("...")` formula into Cell `A1` of any Google Sheet.

---

<!-- Architecture -->
## 🏗️ Architecture

### System Flow
```mermaid
graph TD
    User[Student / Respondent] -->|1. Submit Form| Frontend[Vanilla JS / HTML5 Responder]
    Frontend -->|2. Real-Time Validation| Presets[1-Click Presets & Regex Engine]
    Presets -->|3. POST /api/forms/:id/submit| Backend[FastAPI Async Server]
    Backend -->|4. Store Response| Database[(MongoDB Database)]
    GoogleSheets[Google Sheets] -->|5. GET /api/forms/:id/export.csv?token=...| Backend
    Backend -->|6. Stream CSV Data| GoogleSheets
```

### Directory Structure
```text
PrinceForm/
├── backend/
│   ├── database.py       # MongoDB connections, indexing, and TTL settings
│   ├── models.py         # Pydantic schema validation structures
│   └── main.py           # Routes, auth, session checks, SMTP alerts, and CSP middleware
│
├── frontend/
│   ├── static/
│   │   ├── css/
│   │   │   ├── common.css     # Global variables and typography tokens
│   │   │   ├── dashboard.css  # Builder toolbox widgets and drag styles
│   │   │   ├── form.css       # Responder wizard styles and theme watermarks
│   │   │   └── landing.css    # Landing page styles & responsive media queries
│   │   └── js/
│   │       ├── dashboard.js   # Drag & Drop engine and workspace managers
│   │       └── form.js        # Responder pagination steppers and validation
│   └── templates/
│       ├── landing.html       # Public landing page & interactive demo
│       ├── auth.html          # Split-screen access control
│       ├── dashboard.html     # Creator workspace canvas
│       ├── docs.html          # Documentation Hub
│       ├── docs_quickstart.html # Quickstart Guide
│       ├── docs_validation.html # Validation & Regex Manual
│       ├── docs_sheets.html     # Google Sheets Sync Guide
│       ├── docs_security.html   # Security & Privacy Manual
│       └── docs_hosting.html    # Self-Hosting & API Reference
│
├── scripts/
│   └── admin_reset.py    # Local CLI administrative db override tool
│
├── requirements.txt      # Python dependencies list
├── run.py                # Setup, dependency installer, and server runner
└── render.yaml           # Render deployment configuration manifest
```

---

<!-- Roadmap -->
## 🗺️ Roadmap

- [x] **v3.5**: 1-Click No-Code Validation Presets & Google Sheets Live Sync (`=IMPORTDATA`)
- [x] **v3.0**: Asynchronous DB Migrations & Mobile-Responsive Documentation Hub
- [ ] **v4.0**: Multi-language support (Hindi, Gujarati, Spanish)
- [ ] **v4.2**: Native Webhook Integrations (Slack, Discord, Microsoft Teams)
- [ ] **v4.5**: Offline Form Submissions with Service Worker Caching
- [ ] **v5.0**: Advanced Analytics Dashboard with Graphical Charts

---

<!-- Contributing -->
## 🤝 Contributing

Contributions are welcome! Follow these steps to contribute:

1. **Fork the Repository** on GitHub.
2. **Create a Feature Branch**:
   ```bash
   git checkout -b feature/AmazingFeature
   ```
3. **Commit your Changes**:
   ```bash
   git commit -m "Add AmazingFeature"
   ```
4. **Push to the Branch**:
   ```bash
   git push origin feature/AmazingFeature
   ```
5. **Open a Pull Request**.

---

<!-- License -->
## 📜 License

Distributed under the **MIT License**. Copyright © 2026 **Prince Sanchela**. See [`LICENSE`](LICENSE) for details.

---

<!-- Author & Creator -->
## 👨‍💻 Author & Creator

**PrinceForm** was designed, architected, and built with ❤️ by **[Prince Sanchela](https://github.com/PrinceSanchela)**.

- **GitHub Profile**: [@PrinceSanchela](https://github.com/PrinceSanchela)
- **Project Repository**: [PrinceSanchela/PrinceForm](https://github.com/PrinceSanchela/PrinceForm)

---

<!-- Acknowledgements -->
## 🙌 Acknowledgements

- **Prince Sanchela** for founding and engineering the PrinceForm platform.
- [FastAPI](https://fastapi.tiangolo.com/) for the lightning-fast Python backend framework.
- [MongoDB](https://www.mongodb.com/) for flexible document-based persistence.
- [Google Fonts](https://fonts.google.com/) for the **Outfit**, **Inter**, and **Fira Code** typography.

