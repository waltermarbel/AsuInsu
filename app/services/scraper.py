import logging
import re
from datetime import date
from sqlalchemy.orm import Session
from app.db.models import Claim
from app.core.config import POLICY_RULES, ACCOUNT_HOLDERS

logger = logging.getLogger(__name__)

class ClaimProcessor:
    def __init__(self, db: Session):
        self.db = db

    def normalize_address(self, address: str) -> str:
        if not address:
            return ""
        return address.lower().replace(",", "").replace(".", "").replace("avenue", "ave").replace("street", "st").strip()

    def get_failure_date(self) -> str:
        """Calculates failure date: 1st if today <= 15th, else 15th."""
        today = date.today()
        fail_day = 1 if today.day <= 15 else 15
        return date(today.year, today.month, fail_day).strftime("%m/%d/%Y")

    def assign_policy_and_holder(self, item_data: dict) -> dict:
        """
        Assigns provider and profile ID based on Location (Priority 1) or Category/Rules (Priority 2).
        """
        assigned_provider = None
        assigned_profile_id = None

        # 1. Try Location Matching
        location = item_data.get("location", "").lower()
        if location:
            normalized_loc = self.normalize_address(location)
            for holder in ACCOUNT_HOLDERS:
                holder_addr = self.normalize_address(holder.get("Address", ""))
                holder_name_full = f"{holder.get('First Name', '')} {holder.get('Last Name', '')}".lower()

                # Check fuzzy match on address or exact match on name
                if (holder_addr and holder_addr in normalized_loc) or (holder_name_full in normalized_loc):
                    assigned_provider = holder.get("Plan Type")
                    assigned_profile_id = holder.get("Profile ID")
                    logger.info(f"Assigned {assigned_profile_id} based on Location: {location}")
                    break

        # 2. Fallback to Policy Rules
        if not assigned_profile_id:
            category = item_data.get("category", "").lower().strip()
            # Simple fuzzy matching for category
            rule = POLICY_RULES.get(category) or POLICY_RULES.get("other")

            if rule:
                rec_providers = rule.get("recommended_providers", [])
                # Find first holder that matches a recommended provider
                for provider in rec_providers:
                    for holder in ACCOUNT_HOLDERS:
                        if holder.get("Plan Type", "").lower() == provider.lower():
                            assigned_provider = provider
                            assigned_profile_id = holder.get("Profile ID")
                            break
                    if assigned_profile_id:
                        break

        return {
            "assigned_provider": assigned_provider,
            "assigned_profile_id": assigned_profile_id
        }

    def process_item(self, item_data: dict):
        """
        Processes a single item (from CSV or Scraper), determines logic, and upserts to DB.
        """
        serial = item_data.get("serial_number")
        if not serial:
            logger.warning("Skipping item without serial number")
            return

        # Check existing
        claim = self.db.query(Claim).filter(Claim.serial_number == serial).first()

        if not claim:
            claim = Claim(serial_number=serial)
            logger.info(f"New claim detected for serial: {serial}")

        # If locked, do not update core fields
        if claim.is_locked:
            logger.info(f"Skipping update for locked claim: {serial}")
            return

        # Update basic info
        claim.item_name = item_data.get("item_name")
        claim.brand = item_data.get("brand")
        claim.model = item_data.get("model_number")
        claim.category = item_data.get("category")
        claim.description = item_data.get("description", "Device not working not powering up") # Default logic

        # If external claim ID provided, save it
        if item_data.get("claim_id"):
            claim.claim_id = item_data.get("claim_id")

        # Run Assignment Logic
        assignment = self.assign_policy_and_holder({
            "location": item_data.get("location"),
            "category": claim.category
        })

        claim.assigned_provider = assignment["assigned_provider"]
        claim.assigned_profile_id = assignment["assigned_profile_id"]

        # Set Status
        if claim.assigned_profile_id:
            claim.status = "Ready"
            if not claim.failure_date:
                claim.failure_date = self.get_failure_date()
        else:
            claim.status = "Needs Assignment"

        self.db.add(claim)
        self.db.commit()
        self.db.refresh(claim)
        return claim
