"""
Utility module for ScanLily automation.
Provides logging setup and download functionality.
"""

import logging
import os
import time
from typing import Optional

import requests

import config


def setup_logging(name: str = __name__) -> logging.Logger:
    """
    Set up and return a configured logger instance.

    Args:
        name: Name for the logger instance.

    Returns:
        Configured Logger instance.
    """
    logger = logging.getLogger(name)

    # Avoid adding handlers multiple times
    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_formatter = logging.Formatter(config.LOG_FORMAT)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    # File handler
    if config.LOG_FILE:
        file_handler = logging.FileHandler(config.LOG_FILE)
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(config.LOG_FORMAT)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    return logger


def mask_sensitive_data(data: dict) -> dict:
    """
    Mask sensitive fields in a dictionary for safe logging.

    Args:
        data: Dictionary that may contain sensitive fields.

    Returns:
        Dictionary with sensitive fields masked.
    """
    masked = data.copy()
    for key in masked:
        if any(field in key.lower() for field in config.MASKED_FIELDS):
            masked[key] = "***MASKED***"
    return masked


def download_file(
    url: str,
    destination: str,
    timeout: Optional[int] = None,
    headers: Optional[dict] = None,
) -> bool:
    """
    Download a file from a URL with retry logic.

    Args:
        url: URL to download from.
        destination: Local file path to save the downloaded file.
        timeout: Request timeout in seconds.
        headers: Optional HTTP headers for the request.

    Returns:
        True if download succeeded, False otherwise.
    """
    logger = setup_logging(__name__)
    timeout = timeout or config.SCANLILY_TIMEOUT

    for attempt in range(config.MAX_RETRIES):
        try:
            logger.info(f"Downloading file from {url} (attempt {attempt + 1})")

            response = requests.get(
                url,
                timeout=timeout,
                headers=headers or {},
                stream=True,
            )
            response.raise_for_status()

            # Check file size from headers if available
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > config.MAX_FILE_SIZE:
                logger.error(
                    f"File size {content_length} exceeds maximum allowed "
                    f"size {config.MAX_FILE_SIZE}"
                )
                return False

            # Ensure destination directory exists
            dir_path = os.path.dirname(destination)
            if dir_path:
                os.makedirs(dir_path, exist_ok=True)

            # Download in chunks
            downloaded_size = 0
            with open(destination, "wb") as f:
                for chunk in response.iter_content(
                    chunk_size=config.DOWNLOAD_CHUNK_SIZE
                ):
                    if chunk:
                        downloaded_size += len(chunk)
                        if downloaded_size > config.MAX_FILE_SIZE:
                            logger.error(
                                f"Downloaded size exceeds maximum allowed "
                                f"size {config.MAX_FILE_SIZE}"
                            )
                            os.remove(destination)
                            return False
                        f.write(chunk)

            logger.info(f"Successfully downloaded file to {destination}")
            return True

        except requests.RequestException as e:
            logger.warning(f"Download attempt {attempt + 1} failed: {e}")
            if attempt < config.MAX_RETRIES - 1:
                time.sleep(config.RETRY_DELAY)
            else:
                logger.error(f"Failed to download file after {config.MAX_RETRIES} attempts")

    return False


def validate_file_extension(filename: str) -> bool:
    """
    Validate that a file has an allowed extension.

    Args:
        filename: Name or path of the file.

    Returns:
        True if extension is allowed, False otherwise.
    """
    _, ext = os.path.splitext(filename.lower())
    return ext in config.ALLOWED_EXTENSIONS


def ensure_directory(directory: str) -> bool:
    """
    Ensure a directory exists, creating it if necessary.

    Args:
        directory: Path to the directory.

    Returns:
        True if directory exists or was created, False on error.
    """
    logger = setup_logging(__name__)
    try:
        os.makedirs(directory, exist_ok=True)
        logger.debug(f"Ensured directory exists: {directory}")
        return True
    except OSError as e:
        logger.error(f"Failed to create directory {directory}: {e}")
        return False
