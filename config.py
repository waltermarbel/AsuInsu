"""
Configuration module for ScanLily automation.
Centralizes all constants, API keys, and PII/rules.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


# =============================================================================
# API Configuration
# =============================================================================

# ScanLily configuration
SCANLILY_BASE_URL = os.getenv("SCANLILY_BASE_URL", "https://scanlily.example.com")
SCANLILY_API_KEY = os.getenv("SCANLILY_API_KEY", "")
SCANLILY_TIMEOUT = int(os.getenv("SCANLILY_TIMEOUT", "30"))

# PDFOtter API configuration
PDFOTTER_BASE_URL = os.getenv("PDFOTTER_BASE_URL", "https://api.pdfotter.example.com")
PDFOTTER_API_KEY = os.getenv("PDFOTTER_API_KEY", "")
PDFOTTER_TIMEOUT = int(os.getenv("PDFOTTER_TIMEOUT", "60"))


# =============================================================================
# File and Directory Configuration
# =============================================================================

# Base directory for package storage
PACKAGES_DIR = os.getenv("PACKAGES_DIR", "packages")

# Download settings
DOWNLOAD_CHUNK_SIZE = int(os.getenv("DOWNLOAD_CHUNK_SIZE", "8192"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "2"))


# =============================================================================
# Logging Configuration
# =============================================================================

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = os.getenv(
    "LOG_FORMAT",
    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
LOG_FILE = os.getenv("LOG_FILE", "scanlily.log")


# =============================================================================
# PII and Data Rules
# =============================================================================

# Fields that may contain PII and should be handled carefully
PII_FIELDS = [
    "customer_name",
    "customer_email",
    "customer_phone",
    "customer_address",
    "social_security_number",
    "date_of_birth",
    "account_number",
]

# Fields that should be masked in logs
MASKED_FIELDS = [
    "api_key",
    "password",
    "token",
    "secret",
    "social_security_number",
]

# Maximum allowed file size for downloads (in bytes)
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", str(100 * 1024 * 1024)))  # 100MB

# Allowed file extensions for downloads
ALLOWED_EXTENSIONS = [".pdf", ".json", ".xml", ".csv"]


# =============================================================================
# Validation Rules
# =============================================================================

# Required fields for PDF generation
REQUIRED_PDF_FIELDS = [
    "template_id",
    "data",
]

# Required fields in PDF data payload
REQUIRED_PDF_DATA_FIELDS = [
    "document_type",
    "content",
]
