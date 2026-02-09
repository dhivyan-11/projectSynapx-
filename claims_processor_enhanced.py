"""
Autonomous Insurance Claims Processing Agent

This module processes ACORD Automobile Loss Notice forms, extracts key fields,
validates the data, and routes claims based on business rules.
"""
import json
import re
import sys
import argparse
import logging
import tempfile
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union, Pattern, Match

try:
    import pytesseract
    from pdf2image import convert_from_path
    from PyPDF2 import PdfReader
    HAS_PDF_DEPS = True
except ImportError:
    HAS_PDF_DEPS = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('claims_processor.log')
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class PolicyInformation:
    """Class to hold policy-related information."""
    policyNumber: str = ""
    policyholderName: str = ""
    effectiveDates: str = ""

@dataclass
class IncidentInformation:
    """Class to hold incident-related information."""
    date: str = ""
    time: str = ""
    location: str = ""
    description: str = ""
    claimType: str = ""

@dataclass
class Party:
    """Class to represent involved parties (claimants, third parties)."""
    name: str = ""
    contactDetails: Dict[str, str] = field(default_factory=dict)
    relation: str = ""
    isThirdParty: bool = False

@dataclass
class AssetDetails:
    """Class to hold asset-related information."""
    assetType: str = "Automobile"
    assetId: str = ""  # VIN
    estimatedDamage: Optional[float] = None
    initialEstimate: Optional[float] = None

@dataclass
class OtherDetails:
    """Class to hold miscellaneous claim details."""
    attachments: List[str] = field(default_factory=list)

class ClaimsProcessor:
    """Processes insurance claims from ACORD forms."""
    
    # Define patterns for field extraction
    PATTERNS = {
        'policy_number': [
            r"policy\s*#?[\s:]*([A-Z0-9-]+)",
            r"policy\s*number[\s:]*([A-Z0-9-]+)"
        ],
        'effective_dates': [
            r"effective\s*dates?[\s:]*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})\s*-?\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})?",
            r"from\s+([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})\s+to\s+([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})"
        ],
        'phone': r"\(?([0-9]{3})\)?[\s-]?([0-9]{3})[\s-]?([0-9]{4})",
        'email': r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    }
    
    # Define mandatory fields
    MANDATORY_FIELDS = [
        'policyNumber',
        'policyholderName',
        'effectiveDates',
        'date',
        'time',
        'location',
        'description',
        'assetId',
        'estimatedDamage',
        'initialEstimate',
        'claimType'
    ]
    
    def __init__(self):
        """Initialize the claims processor."""
        self.policy_info = PolicyInformation()
        self.incident_info = IncidentInformation()
        self.parties: List[Party] = []
        self.asset_details = AssetDetails()
        self.other_details = OtherDetails()
        self.missing_fields: List[str] = []
        self.suspicious_keywords = ["fraud", "inconsistent", "staged"]
    
    def process_document(self, document_text: str) -> Dict:
        """
        Process the ACORD form and return structured data.
        
        Args:
            document_text: The text content of the ACORD form
            
        Returns:
            Dict containing the processed claim data
        """
        try:
            logger.info("Starting document processing")
            self._extract_fields(document_text)
            self._validate_fields()
            route, reasoning = self._determine_routing()
            
            return self._generate_output(route, reasoning)
            
        except Exception as e:
            logger.error(f"Error processing document: {str(e)}", exc_info=True)
            return self._generate_error_output(str(e))
    
    def _extract_fields(self, text: str) -> None:
        """Extract all required fields from the document text."""
        # Extract policy information
        self._extract_policy_info(text)
        
        # Extract incident information
        self._extract_incident_info(text)
        
        # Extract asset details
        self._extract_asset_details(text)
        
        # Extract parties
        self._extract_parties(text)
        
        # Extract other details
        self._extract_other_details(text)
        
        # Determine claim type
        self.incident_info.claimType = self._determine_claim_type(text)
    
    def _extract_policy_info(self, text: str) -> None:
        """Extract policy-related information."""
        # Extract policy number
        self.policy_info.policyNumber = self._extract_field(
            text, self.PATTERNS['policy_number']
        )
        
        # Extract policyholder name
        self.policy_info.policyholderName = self._extract_field(
            text, [r"insured['\"]?s?\s*name[\s:]*([^\n]+)",
                  r"policyholder['\"]?s?\s*name[\s:]*([^\n]+)"]
        )
        
        # Extract effective dates
        self.policy_info.effectiveDates = self._extract_effective_dates(text)
    
    def _extract_effective_dates(self, text: str) -> str:
        """Extract and format effective dates."""
        for pattern in self.PATTERNS['effective_dates']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                start_date = match.group(1).strip()
                end_date = match.group(2).strip() if match.lastindex > 1 else ""
                return f"{start_date} - {end_date}" if end_date else start_date
        return ""
    
    def _extract_incident_info(self, text: str) -> None:
        """Extract incident-related information."""
        # Extract incident date and time
        self.incident_info.date = self._extract_field(
            text, [r"date of loss[\s:]*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})",
                  r"incident date[\s:]*([0-9/]+)"]
        )
        
        self.incident_info.time = self._extract_field(
            text, [r"time of loss[\s:]*([0-9:]+\s*[AP]M)",
                  r"time[\s:]*([0-9:]+\s*[AP]M)"]
        )
        
        # Extract location and description
        self.incident_info.location = self._extract_field(
            text, [r"location of loss[\s:]*([^\n]+)",
                  r"incident location[\s:]*([^\n]+)"]
        )
        
        self.incident_info.description = self._extract_field(
            text, [r"description of accident[\s:]*([^\n]+)",
                  r"incident description[\s:]*([^\n]+)"]
        )
    
    def _extract_asset_details(self, text: str) -> None:
        """Extract asset-related information."""
        # Extract VIN
        self.asset_details.assetId = self._extract_field(
            text, [r"VIN[\s:]*([A-HJ-NPR-Z0-9]{17})",
                  r"vehicle identification number[\s:]*([A-HJ-NPR-Z0-9]{17})"]
        )
        
        # Extract estimated damage and initial estimate
        self.asset_details.estimatedDamage = self._extract_monetary_value(
            text, [r"estimated?[\s$:]*([\d,]+)",
                  r"damage[\s$:]*([\d,]+)"]
        )
        
        self.asset_details.initialEstimate = self._extract_monetary_value(
            text, [r"initial[\s-]?estimate[\s$:]*([\d,]+)",
                  r"first[\s-]?estimate[\s$:]*([\d,]+)"]
        )
    
    def _extract_parties(self, text: str) -> None:
        """Extract information about involved parties."""
        # Extract claimant information
        claimant = self._extract_party(
            text,
            name_patterns=[r"insured['\"]?s?\s*name[\s:]*([^\n]+)"],
            relation="Policyholder",
            is_third_party=False
        )
        if claimant:
            self.parties.append(claimant)
        
        # Extract third party information
        third_party = self._extract_party(
            text,
            name_patterns=[r"other\s+driver['\"]?s?\s*name[\s:]*([^\n]+)"],
            relation="Other Driver",
            is_third_party=True
        )
        if third_party:
            self.parties.append(third_party)
    
    def _extract_party(self, text: str, name_patterns: List[str], 
                      relation: str, is_third_party: bool) -> Optional[Party]:
        """Extract information for a single party."""
        name = self._extract_field(text, name_patterns)
        if not name and is_third_party:
            return None
            
        party = Party(
            name=name,
            contactDetails={
                'phone': self._extract_phone(text, name),
                'email': self._extract_email(text, name)
            },
            relation=relation,
            isThirdParty=is_third_party
        )
        return party
    
    def _extract_phone(self, text: str, name: str) -> str:
        """Extract phone number associated with a name."""
        # Look for phone near the name
        name_pattern = re.escape(name)
        phone_pattern = r"(\(?[0-9]{3}\)?[\s-]?[0-9]{3}[\s-]?[0-9]{4})"
        pattern = f"{name_pattern}[^\n]*{phone_pattern}"
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1) if match else ""
    
    def _extract_email(self, text: str, name: str) -> str:
        """Extract email associated with a name."""
        # Look for email near the name
        name_pattern = re.escape(name.split()[0])  # First name only
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        pattern = f"{name_pattern}[^\n]*{email_pattern}"
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(0) if match else ""
    
    def _extract_other_details(self, text: str) -> None:
        """Extract other miscellaneous details."""
        # Check for attachments
        if re.search(r'\b(attached|attachment|photo|document attached)\b', 
                    text, re.IGNORECASE):
            self.other_details.attachments = ["Supporting documents attached"]
    
    def _determine_claim_type(self, text: str) -> str:
        """Determine the type of claim based on the description."""
        text_lower = text.lower()
        if any(keyword in text_lower 
               for keyword in ["injur", "hurt", "pain", "medical"]):
            return "injury"
        return "property"
    
    def _validate_fields(self) -> None:
        """Validate all required fields and check for inconsistencies."""
        self.missing_fields = []
        
        # Check policy information
        self._check_mandatory_field(
            self.policy_info.policyNumber, "Policy Number"
        )
        self._check_mandatory_field(
            self.policy_info.policyholderName, "Policyholder Name"
        )
        self._check_mandatory_field(
            self.policy_info.effectiveDates, "Policy Effective Dates"
        )
        
        # Check incident information
        self._check_mandatory_field(
            self.incident_info.date, "Incident Date"
        )
        self._check_mandatory_field(
            self.incident_info.time, "Incident Time"
        )
        self._check_mandatory_field(
            self.incident_info.location, "Incident Location"
        )
        self._check_mandatory_field(
            self.incident_info.description, "Incident Description"
        )
        
        # Check asset details
        self._check_mandatory_field(
            self.asset_details.assetId, "Vehicle Identification Number (VIN)"
        )
        self._check_mandatory_field(
            self.asset_details.estimatedDamage, "Estimated Damage"
        )
        self._check_mandatory_field(
            self.asset_details.initialEstimate, "Initial Estimate"
        )
        
        # Check claim type
        self._check_mandatory_field(
            self.incident_info.claimType, "Claim Type"
        )
        
        # Validate date format
        if self.incident_info.date:
            try:
                incident_date = datetime.strptime(self.incident_info.date, '%m/%d/%Y')
                if incident_date > datetime.now():
                    self.missing_fields.append("Incident date is in the future")
            except ValueError:
                self.missing_fields.append("Invalid incident date format (expected MM/DD/YYYY)")
    
    def _check_mandatory_field(self, value: any, field_name: str) -> None:
        """Check if a mandatory field is missing or empty."""
        if not value and value != 0:  # Allow 0 as a valid value
            self.missing_fields.append(field_name)
    
    def _check_for_fraud_indicators(self, text: str) -> Tuple[bool, str]:
        """
        Check for potential fraud indicators in the claim.
        Only flags exact matches of: fraud, inconsistent, staged
        """
        # Check for exact suspicious keywords with word boundaries
        match = re.search(r'\b(fraud|inconsistent|staged)\b', text, re.IGNORECASE)
        if match:
            return True, f"Suspicious keyword detected: {match.group(0).lower()}"
            
        return False, ""
    
    def _determine_routing(self) -> Tuple[str, str]:
        """
        Determine the appropriate routing for this claim based on business rules.
        
        Returns:
            Tuple of (route, reasoning)
        """
        # Rule 1: Check for missing mandatory fields
        if self.missing_fields:
            missing_fields_str = ", ".join(self.missing_fields)
            return "Manual Review", f"Missing required fields: {missing_fields_str}"
        
        # Rule 2: Check for fraud indicators
        is_suspicious, reason = self._check_for_fraud_indicators(
            f"{self.incident_info.description} {self.incident_info.location}"
        )
        if is_suspicious:
            return "Investigation Flag", reason
        
        # Rule 3: Check for injury claims
        if self.incident_info.claimType.lower() == "injury":
            return "Specialist Queue", "Injury claim requires specialist review"
        
        # Rule 4: Check for fast-track eligibility
        if (self.asset_details.estimatedDamage is not None and 
            self.asset_details.estimatedDamage < 25000):
            return "Fast-track", (
                f"Estimated damage (${self.asset_details.estimatedDamage:,.2f}) "
                f"is below $25,000 threshold"
            )
        
        # Rule 5: Default routing
        return "Standard Processing", "No special handling required"
    
    def _extract_field(self, text: str, patterns: Union[str, List[str]]) -> str:
        """
        Extract a field from text using multiple possible patterns.
        
        Args:
            text: The text to search in
            patterns: A single pattern or list of patterns to try
            
        Returns:
            The extracted field value or an empty string if not found
        """
        if isinstance(patterns, str):
            patterns = [patterns]
            
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                # Return the first non-None group, or the entire match
                return next((g for g in match.groups() if g is not None), match.group(0)).strip()
        return ""
    
    def _extract_monetary_value(self, text: str, patterns: List[str]) -> Optional[float]:
        """Extract a monetary value from text and convert to float."""
        value_str = self._extract_field(text, patterns)
        if not value_str:
            return None
            
        try:
            # Remove all non-numeric characters except decimal point and minus
            clean_str = re.sub(r'[^\d.-]', '', value_str)
            return float(clean_str)
        except (ValueError, TypeError):
            logger.warning(f"Could not parse monetary value: {value_str}")
            return None
    
    def _generate_output(self, route: str, reasoning: str) -> Dict:
        """
        Generate the final output in the required JSON format.
        
        Args:
            route: The recommended routing for the claim
            reasoning: The reasoning behind the routing decision
            
        Returns:
            Dict containing the processed claim data
        """
        # Convert data classes to dictionaries
        policy_info = asdict(self.policy_info)
        incident_info = asdict(self.incident_info)
        asset_details = asdict(self.asset_details)
        other_details = asdict(self.other_details)
        
        # Prepare parties data
        parties_data = []
        for party in self.parties:
            party_data = asdict(party)
            parties_data.append(party_data)
        
        # Build the output dictionary
        output = {
            "extractedFields": {
                "policyInformation": policy_info,
                "incidentInformation": incident_info,
                "involvedParties": parties_data,
                "assetDetails": asset_details,
                "otherDetails": other_details
            },
            "missingFields": self.missing_fields.copy(),
            "recommendedRoute": route,
            "reasoning": reasoning
        }
        
        logger.info(f"Claim processed. Recommended route: {route}")
        return output
    
    def _generate_error_output(self, error: str) -> Dict:
        """Generate an error response."""
        logger.error(f"Error processing claim: {error}")
        return {
            "error": "Failed to process document",
            "details": error,
            "recommendedRoute": "Error - Manual Review Required",
            "reasoning": f"Processing error: {error}"
        }

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text from a PDF file using OCR if needed.
    
    Args:
        pdf_path: Path to the PDF file
        
    Returns:
        Extracted text from the PDF
    """
    if not HAS_PDF_DEPS:
        raise ImportError(
            "PDF processing dependencies not found. Please install with: "
            "pip install pdf2image pytesseract PyPDF2"
        )
    
    # First try to extract text directly from PDF
    try:
        with open(pdf_path, 'rb') as f:
            reader = PdfReader(f)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            
            # If we got reasonable amount of text, use it
            if len(text.strip()) > 100:  # Arbitrary threshold
                return text
    except Exception as e:
        logger.warning(f"Could not extract text directly from PDF: {e}")
    
    # Fall back to OCR
    logger.info("Extracting text using OCR...")
    try:
        # Convert PDF to images
        images = convert_from_path(pdf_path)
        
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
    """
    Process a file (PDF or text) and return the claim data.
    
    Args:
        file_path: Path to the input file (PDF or text)
        
    Returns:
        Dict containing the processed claim data
    """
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
        logger.error(f"Error processing {file_path}: {str(e)}", exc_info=True)
        return {
            "error": str(e),
            "file": str(file_path),
            "recommendedRoute": "Error - Processing Failed"
        }

def main():
    """Main function to process claims from the command line."""
    parser = argparse.ArgumentParser(
        description='Process insurance claims from ACORD Automobile Loss Notice forms.'
    )
    parser.add_argument(
        'files', 
        nargs='+', 
        help='PDF or text files to process'
    )
    parser.add_argument(
        '--output', 
        '-o', 
        help='Output JSON file (default: print to stdout)'
    )
    parser.add_argument(
        '--verbose', 
        '-v', 
        action='store_true', 
        help='Enable verbose logging'
    )
    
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
