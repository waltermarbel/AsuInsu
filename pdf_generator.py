"""
PDF Generator module for ScanLily automation.
Handles PDFOtter API integration with JSON validation.
"""

import json
import os
from typing import Any, Optional

import requests

import config
from utils import ensure_directory, mask_sensitive_data, setup_logging


class PDFGeneratorError(Exception):
    """Custom exception for PDF generation errors."""

    pass


class ValidationError(PDFGeneratorError):
    """Exception raised when JSON validation fails."""

    pass


class APIError(PDFGeneratorError):
    """Exception raised when API call fails."""

    pass


class PDFGenerator:
    """Handles PDF generation through PDFOtter API."""

    def __init__(self):
        """Initialize the PDFGenerator instance."""
        self.logger = setup_logging(__name__)
        self.session = requests.Session()
        self._setup_session()

    def _setup_session(self) -> None:
        """Configure the requests session with authentication."""
        if config.PDFOTTER_API_KEY:
            self.session.headers.update({
                "Authorization": f"Bearer {config.PDFOTTER_API_KEY}",
                "Content-Type": "application/json",
                "User-Agent": "ScanLily-PDFGenerator/1.0",
            })

    def validate_payload(self, payload: dict[str, Any]) -> bool:
        """
        Validate JSON payload before API call.

        Args:
            payload: Dictionary payload to validate.

        Returns:
            True if validation passes.

        Raises:
            ValidationError: If validation fails.
        """
        self.logger.debug("Validating PDF generation payload")

        # Check for required top-level fields
        missing_fields = []
        for field in config.REQUIRED_PDF_FIELDS:
            if field not in payload:
                missing_fields.append(field)

        if missing_fields:
            raise ValidationError(
                f"Missing required fields in payload: {', '.join(missing_fields)}"
            )

        # Validate 'data' field structure
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ValidationError("'data' field must be a dictionary")

        missing_data_fields = []
        for field in config.REQUIRED_PDF_DATA_FIELDS:
            if field not in data:
                missing_data_fields.append(field)

        if missing_data_fields:
            raise ValidationError(
                f"Missing required fields in data: {', '.join(missing_data_fields)}"
            )

        # Validate template_id is not empty
        template_id = payload.get("template_id")
        if not template_id or not isinstance(template_id, str):
            raise ValidationError("'template_id' must be a non-empty string")

        # Check for PII fields and log warning
        self._check_pii_fields(data)

        self.logger.debug("Payload validation passed")
        return True

    def _check_pii_fields(self, data: dict[str, Any]) -> None:
        """
        Check for PII fields in data and log warnings.

        Args:
            data: Dictionary to check for PII fields.
        """
        pii_fields_lower = {f.lower() for f in config.PII_FIELDS}
        found_pii = []
        for key in data:
            if key.lower() in pii_fields_lower:
                found_pii.append(key)

        if found_pii:
            self.logger.warning(
                f"PII fields detected in payload: {', '.join(found_pii)}. "
                "Ensure proper handling and compliance."
            )

    def validate_json_string(self, json_string: str) -> dict[str, Any]:
        """
        Validate and parse a JSON string.

        Args:
            json_string: JSON string to validate.

        Returns:
            Parsed dictionary.

        Raises:
            ValidationError: If JSON is invalid.
        """
        try:
            return json.loads(json_string)
        except json.JSONDecodeError as e:
            raise ValidationError(f"Invalid JSON: {e}")

    def generate_pdf(
        self,
        template_id: str,
        data: dict[str, Any],
        output_path: Optional[str] = None,
    ) -> str:
        """
        Generate a PDF using PDFOtter API.

        Args:
            template_id: ID of the PDF template to use.
            data: Data to populate the template.
            output_path: Optional path to save the generated PDF.

        Returns:
            Path to the generated PDF file.

        Raises:
            ValidationError: If payload validation fails.
            APIError: If API call fails.
        """
        payload = {
            "template_id": template_id,
            "data": data,
        }

        # Validate payload before API call
        self.validate_payload(payload)

        self.logger.info(f"Generating PDF with template: {template_id}")
        self.logger.debug(f"Payload: {mask_sensitive_data(payload)}")

        try:
            response = self.session.post(
                f"{config.PDFOTTER_BASE_URL}/generate",
                json=payload,
                timeout=config.PDFOTTER_TIMEOUT,
            )
            response.raise_for_status()

            # Determine output path
            if output_path is None:
                output_path = os.path.join(
                    config.PACKAGES_DIR,
                    f"generated_{template_id}.pdf",
                )

            # Ensure output directory exists
            output_dir = os.path.dirname(output_path)
            if output_dir:
                ensure_directory(output_dir)

            # Save PDF content
            with open(output_path, "wb") as f:
                f.write(response.content)

            self.logger.info(f"PDF generated successfully: {output_path}")
            return output_path

        except requests.HTTPError as e:
            error_msg = f"PDFOtter API error: {e}"
            if e.response is not None:
                try:
                    error_detail = e.response.json()
                    error_msg += f" - {error_detail}"
                except (json.JSONDecodeError, ValueError):
                    error_msg += f" - {e.response.text}"
            self.logger.error(error_msg)
            raise APIError(error_msg)

        except requests.RequestException as e:
            error_msg = f"Failed to connect to PDFOtter API: {e}"
            self.logger.error(error_msg)
            raise APIError(error_msg)

    def generate_pdf_from_json_file(
        self,
        json_file_path: str,
        output_path: Optional[str] = None,
    ) -> str:
        """
        Generate a PDF from a JSON configuration file.

        Args:
            json_file_path: Path to JSON file containing template_id and data.
            output_path: Optional path to save the generated PDF.

        Returns:
            Path to the generated PDF file.

        Raises:
            ValidationError: If JSON file is invalid.
            APIError: If API call fails.
        """
        self.logger.info(f"Loading PDF configuration from: {json_file_path}")

        if not os.path.exists(json_file_path):
            raise ValidationError(f"JSON file not found: {json_file_path}")

        try:
            with open(json_file_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValidationError(f"Invalid JSON in file {json_file_path}: {e}")

        template_id = config_data.get("template_id")
        data = config_data.get("data")

        if not template_id:
            raise ValidationError("'template_id' not found in JSON file")
        if not data:
            raise ValidationError("'data' not found in JSON file")

        return self.generate_pdf(template_id, data, output_path)

    def get_templates(self) -> list[dict[str, Any]]:
        """
        Retrieve available PDF templates from PDFOtter API.

        Returns:
            List of available templates.

        Raises:
            APIError: If API call fails.
        """
        self.logger.info("Fetching available PDF templates")

        try:
            response = self.session.get(
                f"{config.PDFOTTER_BASE_URL}/templates",
                timeout=config.PDFOTTER_TIMEOUT,
            )
            response.raise_for_status()

            templates = response.json()
            self.logger.info(f"Retrieved {len(templates)} templates")
            return templates

        except requests.RequestException as e:
            error_msg = f"Failed to fetch templates: {e}"
            self.logger.error(error_msg)
            raise APIError(error_msg)

    def validate_template_id(self, template_id: str) -> bool:
        """
        Validate that a template ID exists.

        Args:
            template_id: Template ID to validate.

        Returns:
            True if template exists.

        Raises:
            ValidationError: If template does not exist.
            APIError: If API call fails.
        """
        try:
            templates = self.get_templates()
            template_ids = [t.get("id") for t in templates if isinstance(t, dict)]

            if template_id not in template_ids:
                raise ValidationError(f"Template '{template_id}' not found")

            return True

        except APIError:
            # If we can't verify, log warning but don't block
            self.logger.warning(
                f"Could not verify template ID '{template_id}' - API unavailable"
            )
            return True
