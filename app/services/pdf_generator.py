import logging
import requests
import base64
import json
import os
from datetime import date
from sqlalchemy.orm import Session
from app.db.models import Claim
from app.core.config import (
    PDF_OTTER_API_KEY,
    PDF_OTTER_TEMPLATE_ID,
    ACCOUNT_HOLDERS,
    READY_DIR
)

logger = logging.getLogger(__name__)

class PDFGenerator:
    def __init__(self, db: Session):
        self.db = db

    def get_holder_by_id(self, profile_id: str):
        for h in ACCOUNT_HOLDERS:
            if h["Profile ID"] == profile_id:
                return h
        return None

    def generate_pdf_for_claim(self, claim_id_db: int):
        """
        Generates a PDF for a specific claim record in the DB using PDF Otter API.
        """
        claim = self.db.query(Claim).filter(Claim.id == claim_id_db).first()
        if not claim:
            return {"error": "Claim not found"}

        if claim.is_locked:
            return {"status": "Already Locked", "pdf_path": claim.pdf_path}

        # Validation
        if not claim.claim_id:
            return {"error": "Missing Claim ID - Cannot generate PDF"}

        holder = self.get_holder_by_id(claim.assigned_profile_id)
        if not holder:
            return {"error": f"Assigned Account Holder ({claim.assigned_profile_id}) not found in config"}

        # Prepare Payload for PDF Otter
        pdf_data = {
            'First name': holder.get('First Name', ''),
            'Last name': holder.get('Last Name', ''),
            'Enrolled phone number': holder.get('Phone Number', ''),
            'Email address': holder.get('Email', ''),
            'Address on account': holder.get('Address', ''),
            'City': holder.get('City', ''),
            'State': holder.get('State', ''),
            'ZIP Code': holder.get('ZIP', ''),
            'Brand': claim.brand or "N/A",
            'Model number': claim.model or "N/A",
            'Serial number': claim.serial_number or "N/A",
            'Claim ID': claim.claim_id,
            'Date of failure MM/DD/YYYY': claim.failure_date,
            'Describe what happened 1': claim.description,
            'Signature of enrolled account holder': holder.get('Signature_Base64', ''),
            'Date MM/DD/YYYY': date.today().strftime("%m/%d/%Y")
        }

        # Call PDF Otter
        api_url = f"https://www.pdfotter.com/api/v1/pdf_templates/{PDF_OTTER_TEMPLATE_ID}/fill"
        try:
            logger.info(f"Sending PDF generation request for Claim {claim.claim_id}...")
            response = requests.post(
                api_url,
                auth=(PDF_OTTER_API_KEY, ''),
                json={'data': pdf_data},
                timeout=45
            )

            if response.status_code == 200:
                # Save PDF locally
                filename = f"Claim_{claim.claim_id}_{claim.brand}_{claim.serial_number}.pdf".replace("/", "_").replace(" ", "_")
                file_path = READY_DIR / filename
                READY_DIR.mkdir(parents=True, exist_ok=True)

                with open(file_path, "wb") as f:
                    f.write(response.content)

                logger.info(f"PDF saved to {file_path}")

                # Update DB State
                claim.pdf_generated = True
                claim.pdf_path = str(file_path)
                claim.is_locked = True
                claim.status = "PDF Generated"

                self.db.commit()
                return {"status": "Success", "path": str(file_path), "filename": filename}
            else:
                logger.error(f"PDF Otter Error: {response.status_code} - {response.text}")
                return {"error": f"API Error: {response.status_code}", "details": response.text}

        except Exception as e:
            logger.error(f"Exception generating PDF: {e}")
            return {"error": str(e)}
