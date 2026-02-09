# Insurance Claims Processing Agent

This project implements an autonomous insurance claims processing agent that extracts and processes information from ACORD Automobile Loss Notice forms.

## Features

- Extracts key fields from ACORD Automobile Loss Notice forms
- Identifies missing or inconsistent fields
- Classifies claims based on completeness
- Provides structured output in JSON format

## Prerequisites

- Python 3.8+
- Tesseract OCR (for text extraction from PDFs)
- Poppler (for PDF to image conversion)

## Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd <repository-directory>
   ```

2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Install Tesseract OCR:
   - Windows: Download and install from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki)
   - macOS: `brew install tesseract`
   - Linux: `sudo apt-get install tesseract-ocr`

4. Install Poppler (for PDF to image conversion):
   - Windows: Download and install from [Poppler for Windows](https://github.com/oschwartz10612/poppler-windows)
   - macOS: `brew install poppler`
   - Linux: `sudo apt-get install poppler-utils`

## Usage

1. Place your ACORD form PDFs in the project directory
2. Run the processor:
   ```bash
   python claims_processor.py
   ```

## Output Format

The script outputs a JSON object containing the extracted information, including:
- Policy Information
- Incident Details
- Claimant Information
- Asset Details
- Missing Fields
- Claim Status

## Example Output

```json
{
  "policy_info": {
    "policy_number": "POL12345678",
    "policyholder_name": "JOHN DOE",
    "effective_dates": ""
  },
  "incident_info": {
    "date": "02/08/2024",
    "time": "14:30",
    "location": "123 MAIN ST, ANYTOWN, CA 12345",
    "description": "Rear-ended while stopped at traffic light"
  },
  "claimant": {
    "name": "JOHN DOE",
    "contact_details": "",
    "relation": ""
  },
  "asset_details": {
    "asset_type": "Automobile",
    "asset_id": "1HGCM82633A123456",
    "estimated_damage": "$3,500"
  },
  "missing_fields": ["Policyholder Contact", "Third Party Information"],
  "status": "Incomplete - Missing required fields"
}
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
