"""
Inventory synchronization module for ScanLily automation.
Handles scraping ScanLily and creating package directories.
"""

import json
import os
import re
from typing import Any, Optional

import requests
from bs4 import BeautifulSoup

import config
from utils import (
    download_file,
    ensure_directory,
    setup_logging,
    validate_file_extension,
)


class InventorySync:
    """Handles inventory synchronization from ScanLily."""

    def __init__(self):
        """Initialize the InventorySync instance."""
        self.logger = setup_logging(__name__)
        self.session = requests.Session()
        self._setup_session()

    def _setup_session(self) -> None:
        """Configure the requests session with authentication."""
        if config.SCANLILY_API_KEY:
            self.session.headers.update({
                "Authorization": f"Bearer {config.SCANLILY_API_KEY}",
                "User-Agent": "ScanLily-Automation/1.0",
            })

    def scrape_inventory(self, url: Optional[str] = None) -> list[dict[str, Any]]:
        """
        Scrape inventory data from ScanLily.

        Args:
            url: Optional URL to scrape. Defaults to configured base URL.

        Returns:
            List of inventory items as dictionaries.
        """
        target_url = url or f"{config.SCANLILY_BASE_URL}/inventory"
        self.logger.info(f"Scraping inventory from {target_url}")

        try:
            response = self.session.get(
                target_url,
                timeout=config.SCANLILY_TIMEOUT,
            )
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")
            inventory_items = self._parse_inventory_page(soup)

            self.logger.info(f"Found {len(inventory_items)} inventory items")
            return inventory_items

        except requests.RequestException as e:
            self.logger.error(f"Failed to scrape inventory: {e}")
            return []

    def _parse_inventory_page(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """
        Parse inventory items from BeautifulSoup object.

        Args:
            soup: BeautifulSoup object of the inventory page.

        Returns:
            List of parsed inventory items.
        """
        items = []

        # Look for common inventory item structures
        # Adjust selectors based on actual ScanLily page structure
        item_containers = soup.find_all("div", class_=re.compile(r"inventory[-_]?item"))

        for container in item_containers:
            item = self._extract_item_data(container)
            if item:
                items.append(item)

        # Alternative: Look for table rows
        if not items:
            table_rows = soup.find_all("tr", class_=re.compile(r"item[-_]?row"))
            for row in table_rows:
                item = self._extract_table_row_data(row)
                if item:
                    items.append(item)

        return items

    def _extract_item_data(self, container: Any) -> Optional[dict[str, Any]]:
        """
        Extract item data from a container element.

        Args:
            container: BeautifulSoup element containing item data.

        Returns:
            Dictionary of item data or None if extraction fails.
        """
        try:
            item_id = container.get("data-id") or container.find(
                class_=re.compile(r"item[-_]?id")
            )
            name = container.find(class_=re.compile(r"item[-_]?name"))
            quantity = container.find(class_=re.compile(r"quantity"))
            status = container.find(class_=re.compile(r"status"))

            if item_id:
                return {
                    "id": item_id.text.strip() if hasattr(item_id, "text") else str(item_id),
                    "name": name.text.strip() if name else "",
                    "quantity": int(quantity.text.strip()) if quantity else 0,
                    "status": status.text.strip() if status else "unknown",
                }
        except (AttributeError, ValueError) as e:
            self.logger.debug(f"Failed to extract item data: {e}")

        return None

    def _extract_table_row_data(self, row: Any) -> Optional[dict[str, Any]]:
        """
        Extract item data from a table row.

        Args:
            row: BeautifulSoup table row element.

        Returns:
            Dictionary of item data or None if extraction fails.
        """
        try:
            cells = row.find_all("td")
            if len(cells) >= 3:
                return {
                    "id": cells[0].text.strip(),
                    "name": cells[1].text.strip(),
                    "quantity": int(cells[2].text.strip()),
                    "status": cells[3].text.strip() if len(cells) > 3 else "unknown",
                }
        except (AttributeError, ValueError, IndexError) as e:
            self.logger.debug(f"Failed to extract table row data: {e}")

        return None

    def create_package_directory(self, package_id: str) -> str:
        """
        Create a directory for a package.

        Args:
            package_id: Unique identifier for the package.

        Returns:
            Path to the created directory.

        Raises:
            OSError: If directory creation fails.
        """
        # Sanitize package_id to prevent path traversal
        safe_id = self._sanitize_path_component(package_id)
        package_path = os.path.join(config.PACKAGES_DIR, safe_id)

        if not ensure_directory(package_path):
            raise OSError(f"Failed to create package directory: {package_path}")

        self.logger.info(f"Created package directory: {package_path}")
        return package_path

    def _sanitize_path_component(self, component: str) -> str:
        """
        Sanitize a path component to prevent path traversal attacks.

        Args:
            component: Path component to sanitize.

        Returns:
            Sanitized path component.
        """
        # Remove any path separators and parent directory references
        sanitized = re.sub(r'[/\\]', '_', component)
        sanitized = re.sub(r'\.\.', '_', sanitized)
        # Remove any non-alphanumeric characters except underscore and hyphen
        sanitized = re.sub(r'[^\w\-]', '_', sanitized)
        return sanitized

    def sync_inventory_to_filesystem(
        self,
        items: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, str]:
        """
        Synchronize inventory items to the filesystem.

        Args:
            items: Optional list of inventory items. If None, will scrape from ScanLily.

        Returns:
            Dictionary mapping item IDs to their directory paths.
        """
        if items is None:
            items = self.scrape_inventory()

        # Ensure base packages directory exists
        ensure_directory(config.PACKAGES_DIR)

        results = {}
        for item in items:
            item_id = item.get("id")
            if not item_id:
                self.logger.warning("Skipping item without ID")
                continue

            try:
                package_path = self.create_package_directory(item_id)

                # Save item metadata
                metadata_path = os.path.join(package_path, "metadata.json")
                with open(metadata_path, "w", encoding="utf-8") as f:
                    json.dump(item, f, indent=2)

                results[item_id] = package_path
                self.logger.info(f"Synced item {item_id} to {package_path}")

            except OSError as e:
                self.logger.error(f"Failed to sync item {item_id}: {e}")

        return results

    def download_item_files(
        self,
        item_id: str,
        file_urls: list[str],
    ) -> list[str]:
        """
        Download files for an inventory item.

        Args:
            item_id: ID of the inventory item.
            file_urls: List of URLs to download.

        Returns:
            List of successfully downloaded file paths.
        """
        package_path = os.path.join(
            config.PACKAGES_DIR,
            self._sanitize_path_component(item_id),
        )

        if not os.path.exists(package_path):
            self.create_package_directory(item_id)

        downloaded = []
        for url in file_urls:
            filename = os.path.basename(url)

            if not validate_file_extension(filename):
                self.logger.warning(f"Skipping file with invalid extension: {filename}")
                continue

            destination = os.path.join(package_path, filename)

            headers = {}
            if config.SCANLILY_API_KEY:
                headers["Authorization"] = f"Bearer {config.SCANLILY_API_KEY}"

            if download_file(url, destination, headers=headers):
                downloaded.append(destination)

        return downloaded

    def cleanup_package(self, package_id: str) -> bool:
        """
        Remove a package directory and its contents.

        Args:
            package_id: ID of the package to remove.

        Returns:
            True if cleanup succeeded, False otherwise.
        """
        safe_id = self._sanitize_path_component(package_id)
        package_path = os.path.join(config.PACKAGES_DIR, safe_id)

        if not os.path.exists(package_path):
            self.logger.warning(f"Package directory does not exist: {package_path}")
            return True

        try:
            import shutil
            shutil.rmtree(package_path)
            self.logger.info(f"Cleaned up package directory: {package_path}")
            return True
        except OSError as e:
            self.logger.error(f"Failed to cleanup package {package_id}: {e}")
            return False
