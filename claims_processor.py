import json
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime
import re

@dataclass
class PolicyInfo:
    policy_number: str = ""
    policyholder_name: str = ""
    effective_dates: str = ""

@dataclass
class IncidentInfo:
    date: str = ""
    time: str = ""
    location: str = ""
    description: str = ""

@dataclass
class InvolvedParty:
    name: str = ""
    contact_details: str = ""
    relation: str = ""

@dataclass
class AssetDetails:
    asset_type: str = "Automobile"  # Default for this form
    asset_id: str = ""  # VIN
    estimated_damage: str = ""

class ACORDFormProcessor:
    def __init__(self):
        self.policy_info = PolicyInfo()
        self.incident_info = IncidentInfo()
        self.claimant = InvolvedParty()
        self.third_parties: List[InvolvedParty] = []
        self.asset_details = AssetDetails()
        self.missing_fields: List[str] = []
        
    def extract_text_from_pdf(self, pdf_path: str) -> str:
        """Extract text from PDF using OCR."""
        # This is a placeholder - in a real implementation, you would use:
        # 1. pdf2image to convert PDF to images
        # 2. pytesseract to perform OCR on the images
        # For now, we'll return a sample string for demonstration
        return """
        AUTOMOBILE LOSS NOTICE
        DATE: 02/09/2024
        POLICY NUMBER: POL12345678
        NAME OF INSURED: JOHN DOE
        DATE OF LOSS: 02/08/2024
        TIME: 14:30
        LOCATION OF LOSS: 123 MAIN ST, ANYTOWN, CA 12345
        DESCRIPTION OF ACCIDENT: Rear-ended while stopped at traffic light
        VIN: 1HGCM82633A123456
        ESTIMATE AMOUNT: $3,500
        """

    def parse_text(self, text: str):
        """Parse the extracted text and populate the data classes."""
        # Policy Information
        self.policy_info.policy_number = self._extract_field(text, "POLICY NUMBER:")
        self.policy_info.policyholder_name = self._extract_field(text, "NAME OF INSURED:")
        
        # Incident Information
        self.incident_info.date = self._extract_field(text, "DATE OF LOSS:")
        self.incident_info.time = self._extract_field(text, "TIME:")
        self.incident_info.location = self._extract_field(text, "LOCATION OF LOSS:")
        self.incident_info.description = self._extract_field(text, "DESCRIPTION OF ACCIDENT:")
        
        # Asset Details
        self.asset_details.asset_id = self._extract_field(text, "VIN:")
        self.asset_details.estimated_damage = self._extract_field(text, "ESTIMATE AMOUNT:")
        
        # Claimant (simplified for this example)
        self.claimant.name = self.policy_info.policyholder_name
        
        # Check for missing required fields
        self._check_required_fields()
    
    def _extract_field(self, text: str, field_name: str) -> str:
        """Helper method to extract field values from text."""
        pattern = re.escape(field_name) + r'\s*([^\n]+)'
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1).strip() if match else ""
    
    def _check_required_fields(self):
        """Check for missing required fields."""
        required_fields = [
            (self.policy_info.policy_number, "Policy Number"),
            (self.policy_info.policyholder_name, "Policyholder Name"),
            (self.incident_info.date, "Incident Date"),
            (self.incident_info.location, "Incident Location"),
            (self.asset_details.asset_id, "Vehicle Identification Number (VIN)"),
        ]
        
        for field_value, field_name in required_fields:
            if not field_value:
                self.missing_fields.append(field_name)
    
    def classify_claim(self) -> str:
        """Classify the claim based on available information."""
        if not self.missing_fields:
            return "Complete"
        return "Incomplete - Missing required fields"
    
    def to_dict(self) -> Dict:
        """Convert the processed data to a dictionary."""
        return {
            "policy_info": asdict(self.policy_info),
            "incident_info": asdict(self.incident_info),
            "claimant": asdict(self.claimant),
            "asset_details": asdict(self.asset_details),
            "missing_fields": self.missing_fields,
            "status": self.classify_claim()
        }

def process_acord_form(pdf_path: str) -> Dict:
    """Process an ACORD form and return the extracted data."""
    processor = ACORDFormProcessor()
    text = processor.extract_text_from_pdf(pdf_path)
    processor.parse_text(text)
    return processor.to_dict()

if __name__ == "__main__":
    # Example usage
    result = process_acord_form("ACORD-Automobile-Loss-Notice-12.05.16.pdf")
    print(json.dumps(result, indent=2))
