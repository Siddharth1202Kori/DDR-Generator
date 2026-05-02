# DDR Generator: Automated Building Diagnostic Reporting

DDR Generator is an AI-powered pipeline that transforms raw building inspection data and thermal imagery into professional, high-fidelity **Detailed Diagnostic Reports (DDR)**. 

Designed for **UrbanRoof**, this tool uses advanced computer vision and Large Language Models (LLMs) to automate the tedious process of mapping thermal anomalies to specific property areas and generating technical descriptions.

## 🚀 Key Features

- **Automated Thermal-Visual Mapping**: Uses bounding-box analysis to correctly pair Infrared (IR) and Visual Reference photos from complex FLIR PDF exports.
- **AI-Driven Data Extraction**: Leverages **Groq (Llama 3.3 70B)** to convert unstructured inspection notes into structured JSON data.
- **Technical Analysis**: Automatically calculates temperature differentials ($\Delta T$) and assigns severity levels (Low, Medium, High, Critical).
- **Premium Branding**: Generates professional PDF reports using a corporate Navy and Orange design system via **WeasyPrint**.
- **Conflict Detection**: Built-in logic flags discrepancies between visual observations and thermal readings.
- **Checkpoint System**: Resume the pipeline from any stage to save API costs and time.

## 🛠️ Project Structure

```text
├── ingestion/          # PDF parsing & image extraction
├── extraction/         # LLM logic and Groq interface
├── merging/            # Data consolidation & conflict detection
├── report/             # Jinja2 templates & CSS styling
├── inputs/             # Place your input PDFs here
├── outputs/            # Generated reports and logs
├── tmp/                # Staging area for extracted images
└── main.py             # Main entry point
```

## 📋 Prerequisites

- Python 3.9+
- [Groq API Key](https://console.groq.com/)
- System dependencies for WeasyPrint (see [WeasyPrint docs](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation))

## ⚙️ Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/ddr-generator.git
   cd ddr-generator
   ```

2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Set up your environment variables:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and add your `GROQ_API_KEY`.

## 📖 Usage

1. Place your input PDFs in the `inputs/` folder.
2. Update the paths in your `.env` file if necessary.
3. Run the pipeline:
   ```bash
   python main.py
   ```

### Command Line Options
- `--from-merged tmp/merged_report.json`: Skip extraction and re-generate the report from existing JSON.
- `--stage extraction`: Run only up to the extraction stage.

## 📄 License
Internal use only for UrbanRoof technical teams.
