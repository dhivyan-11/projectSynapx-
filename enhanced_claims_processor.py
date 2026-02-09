import json
import re
import sys
import argparse
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Union
import logging
import tempfile
from pathlib import Path

try:
    import pytesseract
    from pdf2image import convert_from_path
    from PyPDF2 import PdfReader
    HAS_PDF_DEPS = True
except ImportError:
    HAS_PDF_DEPS = False

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class PolicyInformation:
    policyNumber: str = ""
    policyholderName: str = ""
    effectiveDates: str = ""

@dataclass
class IncidentInformation:
    date: str = ""
    time: str = ""
    location: str = ""
    description: str = ""
    claimType: str = ""

@dataclass
class Party:
    name: str = ""
    contactDetails: str = ""
    relation: str = ""
    isThirdParty: bool = False

@dataclass
class AssetDetails:
    assetType: str = ""
    assetId: str = ""  # VIN
    estimatedDamage: Optional[float] = None
    initialEstimate: Optional[float] = None

class ClaimsProcessor:
    def __init__(self):
        self.policy_info = PolicyInformation()
        self.incident_info = IncidentInformation()
        self.parties: List[Party] = []
        self.asset_details = AssetDetails()
        self.attachments: List[str] = []
        self.missing_fields: List[str] = []
        self.suspicious_keywords = ["fraud", "inconsistent", "staged", "fake", "scam"]
        
    def process_document(self, document_text: str) -> Dict:
        """Process the ACORD form and return structured data."""
        try:
            # In a real implementation, this would parse the actual document
            # For now, we'll use a sample document
            self._extract_fields(document_text)
            self._validate_fields()
            route, reasoning = self._determine_routing()
            
            return self._generate_output(route, reasoning)
            
        except Exception as e:
            logger.error(f"Error processing document: {str(e)}")
            return self._generate_error_output(str(e))
    
    def _extract_fields(self, text: str) -> None:
        """Extract fields from the document text."""
        # Sample extraction - in reality, this would use OCR/text extraction
        self.policy_info.policyNumber = self._extract_field(
            text, 
            [r"policy\s*#?[:\"]?\s*([A-Z0-9-]+)", 
             r"policy\s*number[:\"]?\s*([A-Z0-9-]+)"]
        )
        self.policy_info.policyholderName = self._extract_field(
            text, 
            [r"insured['\"]?s?\s*name[:\"]?\s*([^\n]+)",
             r"policyholder['\"]?s?\s*name[:\"]?\s*([^\n]+)"]
        )
        
        # Extract incident details
        self.incident_info.date = self._extract_field(
            text, 
            [r"date of loss[:\"]?\s*([0-9/]+)",
             r"incident date[:\"]?\s*([0-9/]+)"]
        )
        self.incident_info.time = self._extract_field(
            text, 
            [r"time of loss[:\"]?\s*([0-9:]+\s*[AP]M)",
             r"time[:\"]?\s*([0-9:]+\s*[AP]M)"]
        )
        self.incident_info.location = self._extract_field(
            text, 
            [r"location of loss[:\"]?\s*([^\n]+)",
             r"incident location[:\"]?\s*([^\n]+)"]
        )
        self.incident_info.description = self._extract_field(
            text, 
            [r"description of accident[:\"]?\s*([^\n]+)",
             r"incident description[:\"]?\s*([^\n]+)"]
        )
        
        # Extract asset details
        self.asset_details.assetType = "Automobile"
        self.asset_details.assetId = self._extract_field(
            text, 
            [r"VIN[:\"]?\s*([A-Z0-9]+)",
             r"vehicle identification number[:\"]?\s*([A-Z0-9]+)"]
        )
        
        # Extract damage amount and convert to float
        damage_str = self._extract_field(
            text, 
            [r"estimate[d]?[\s\$:]*([\d,]+)",
             r"damage[\s\$:]*([\d,]+)"]
        )
        if damage_str:
            try:
                self.asset_details.estimatedDamage = float(damage_str.replace(',', ''))
            except (ValueError, AttributeError):
                logger.warning(f"Could not parse damage amount: {damage_str}")
        
        # Extract parties
        self._extract_parties(text)
        
        # Determine claim type
        self.incident_info.claimType = self._determine_claim_type(text)
    
    def _extract_field(self, text: str, patterns: List[str]) -> str:
        """Extract a field using multiple possible patterns."""
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return ""
    
    def _extract_parties(self, text: str) -> None:
        """Extract involved parties from the document."""
        # Extract claimant information
        claimant = Party(
            name=self._extract_field(
                text, 
                [r"insured['\"]?s?\s*name[:\"]?\s*([^\n]+)"]
            ),
            contactDetails=self._extract_field(
                text, 
                [r"insured['\"]?s?\s*phone[:\"]?\s*([^\n]+)"]
            ),
            relation="Policyholder",
            isThirdParty=False
        )
        self.parties.append(claimant)
        
        # Look for third parties
        third_party_name = self._extract_field(
            text, 
            [r"other driver['\"]?s?\s*name[:\"]?\s*([^\n]+)"]
        )
        if third_party_name:
            third_party = Party(
                name=third_party_name,
                contactDetails=self._extract_field(
                    text, 
                    [r"other driver['\"]?s?\s*phone[:\"]?\s*([^\n]+)"]
                ),
                relation="Other Driver",
                isThirdParty=True
            )
            self.parties.append(third_party)
    
    def _determine_claim_type(self, text: str) -> str:
        """Determine the type of claim based on the description."""
        text_lower = text.lower()
        if any(keyword in text_lower for keyword in ["injur", "hurt", "pain", "medical"]):
            return "injury"
        return "property"
    
    def _validate_fields(self) -> None:
        """Validate all required fields and check for inconsistencies."""
        required_fields = [
            (self.policy_info.policyNumber, "Policy Number"),
            (self.policy_info.policyholderName, "Policyholder Name"),
            (self.incident_info.date, "Incident Date"),
            (self.incident_info.location, "Incident Location"),
            (self.asset_details.assetId, "Vehicle Identification Number (VIN)"),
            (self.policy_info.effectiveDates, "Policy Effective Dates"),
            (self.incident_info.time, "Incident Time"),
            (self.incident_info.description, "Incident Description")
        ]
        
        self.missing_fields = [field_name for value, field_name in required_fields if not value]
        
        # Check for date inconsistencies
        try:
            if self.incident_info.date:
                incident_date = datetime.strptime(self.incident_info.date, '%m/%d/%Y')
                if incident_date > datetime.now():
                    self.missing_fields.append("Incident date is in the future")
        except ValueError:
            self.missing_fields.append("Invalid incident date format (expected MM/DD/YYYY)")
    
    def _check_for_fraud_indicators(self, text: str) -> Tuple[bool, str]:
        """Check for potential fraud indicators in the claim."""
        text_lower = text.lower()
        
        # Check for suspicious keywords
        found_keywords = [kw for kw in self.suspicious_keywords if kw in text_lower]
        if found_keywords:
            return True, f"Suspicious keywords detected: {', '.join(found_keywords)}"
            
        # Check for inconsistencies in the description
        if self.incident_info.description and len(self.incident_info.description) < 10:
            return True, "Description is too brief"
            
        return False, ""
    
    def _determine_routing(self) -> Tuple[str, str]:
        """Determine the appropriate routing for this claim."""
        # Rule 1: Check for missing mandatory fields
        if self.missing_fields:
            return "Manual Review", f"Missing required fields: {', '.join(self.missing_fields[:3])}..."
        
        # Rule 2: Check for fraud indicators
        is_suspicious, reason = self._check_for_fraud_indicators(
            f"{self.incident_info.description} {self.incident_info.location}"
        )
        if is_suspicious:
            return "Investigation Flag", f"Potential fraud detected: {reason}"
        
        # Rule 3: Check for injury claims
        if self.incident_info.claimType == "injury":
            return "Specialist Queue", "Injury claim requires specialist review"
        
        # Rule 4: Check for fast-track eligibility
        if self.asset_details.estimatedDamage is not None and self.asset_details.estimatedDamage < 25000:
            return "Fast-track", f"Estimated damage (${self.asset_details.estimatedDamage:,.2f}) below $25,000 threshold"
        
        # Default routing
        return "Standard Processing", "No special handling required"
    
    def _generate_output(self, route: str, reasoning: str) -> Dict:
        """Generate the final output in the required JSON format."""
        return {
            "extractedFields": {
                "policyInformation": asdict(self.policy_info),
                "incidentInformation": asdict(self.incident_info),
                "involvedParties": [asdict(party) for party in self.parties],
                "assetDetails": asdict(self.asset_details),
                "otherDetails": {
                    "attachments": self.attachments
                }
            },
            "missingFields": self.missing_fields,
            "recommendedRoute": route,
            "reasoning": reasoning
        }
    
    def _generate_error_output(self, error: str) -> Dict:
        """Generate an error response."""
        return {
            "error": "Failed to process document",
            "details": error,
            "recommendedRoute": "Error - Manual Review Required",
            "reasoning": f"Processing error: {error}"
        }

def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from a PDF file using OCR."""
    if not HAS_PDF_DEPS:
        raise ImportError(
            "PDF processing dependencies not found. Please install with: "
            "pip install pdf2image pytesseract PyPDF2"
        )
    
    # First try to extract text directly from PDF
    try:
        with open(pdf_path, 'rb') as f:
            reader = PdfReader(f)
            text = "\n".join(page.extract_text() for page in reader.pages)
            
            # If we got reasonable amount of text, use it
            if len(text.strip()) > 100:  # Arbitrary threshold
                return text
    except Exception as e:
        logger.warning(f"Could not extract text directly from PDF: {e}")
    
    # Fall back to OCR
    logger.info("Extracting text using OCR...")
    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            # Convert PDF to images
            images = convert_from_path(pdf_path, output_folder=temp_dir)
            
            # Extract text from each image
            texts = []
            for i, image in enumerate(images):
                text = pytesseract.image_to_string(image)
                texts.append(text)
                logger.debug(f"Extracted text from page {i+1}: {len(text)} characters")
                
            return "\n\n".join(texts)
            
        except Exception as e:
            raise RuntimeError(f"Failed to process PDF with OCR: {str(e)}")

def process_file(file_path: str) -> Dict:
    """Process a file (PDF or text) and return the claim data."""
    file_path = Path(file_path)
    
    if not file_path.exists():
        return {
            "error": "File not found",
            "file": str(file_path),
            "recommendedRoute": "Error - File Not Found"
        }
    
    try:
        processor = ClaimsProcessor()
        
        if file_path.suffix.lower() == '.pdf':
            text = extract_text_from_pdf(str(file_path))
        else:
            text = file_path.read_text(encoding='utf-8', errors='ignore')
        
        return processor.process_document(text)
        
    except Exception as e:
        logger.error(f"Error processing {file_path}: {str(e)}")
        return {
            "error": str(e),
            "file": str(file_path),
            "recommendedRoute": "Error - Processing Failed"
        }

def main():
    """Main function to process claims from command line."""
    parser = argparse.ArgumentParser(description='Process insurance claims from ACORD forms.')
    parser.add_argument('files', nargs='+', help='PDF or text files to process')
    parser.add_argument('--output', '-o', help='Output JSON file (default: print to stdout)')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format='%(asctime)s - %(levelname)s - %(message)s')
    
    # Process each file
    results = {}
    for file_path in args.files:
        logger.info(f"Processing {file_path}...")
        result = process_file(file_path)
        results[str(file_path)] = result
        
        # Print individual result
        print(f"\nResults for {file_path}:")
        print(json.dumps(result, indent=2))
    
    # Save combined results if output file is specified
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2)
        logger.info(f"Saved results to {args.output}")

if __name__ == "__main__":
    main()
