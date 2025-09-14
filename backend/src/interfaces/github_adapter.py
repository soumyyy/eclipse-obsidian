"""
GitHub Adapter Implementation

This module provides adapter for GitHub API integration,
handling repository operations and data fetching.
"""

import asyncio
import base64
from typing import List, Dict, Any, Optional
import aiohttp

from ..core.config import settings
from ..core.exceptions import ExternalServiceException
from ..core.logging import get_logger

logger = get_logger(__name__)


class GitHubAdapter:
    """
    Adapter for GitHub API operations.

    Handles repository fetching, file operations, and GitHub integrations.
    """

    def __init__(self):
        """Initialize the GitHub adapter."""
        self.base_url = "https://api.github.com"
        self.session: Optional[aiohttp.ClientSession] = None
        self._auth_headers = self._get_auth_headers()

    def _get_auth_headers(self) -> Dict[str, str]:
        """Get authentication headers for GitHub API."""
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "Eclipse-Backend/1.0"
        }

        if settings.github.token:
            headers["Authorization"] = f"token {settings.github.token}"

        return headers

    async def _ensure_session(self):
        """Ensure aiohttp session is created."""
        if self.session is None:
            self.session = aiohttp.ClientSession(headers=self._auth_headers)

    async def close(self):
        """Close the aiohttp session."""
        if self.session:
            await self.session.close()
            self.session = None

    async def get_repository_info(self, owner: str, repo: str) -> Dict[str, Any]:
        """
        Get repository information.

        Args:
            owner: Repository owner
            repo: Repository name

        Returns:
            Repository information
        """
        await self._ensure_session()

        url = f"{self.base_url}/repos/{owner}/{repo}"

        try:
            async with self.session.get(url) as response:
                if response.status == 200:
                    return await response.json()
                elif response.status == 404:
                    raise ExternalServiceException(f"Repository {owner}/{repo} not found")
                elif response.status == 401:
                    raise ExternalServiceException("GitHub authentication failed")
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def list_repository_contents(
        self,
        owner: str,
        repo: str,
        path: str = "",
        ref: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        List repository contents.

        Args:
            owner: Repository owner
            repo: Repository name
            path: Path within repository
            ref: Git reference (branch/tag/commit)

        Returns:
            List of repository contents
        """
        await self._ensure_session()

        url = f"{self.base_url}/repos/{owner}/{repo}/contents/{path}"
        params = {}
        if ref:
            params["ref"] = ref

        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    return await response.json()
                elif response.status == 404:
                    raise ExternalServiceException(f"Path {path} not found in {owner}/{repo}")
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: Optional[str] = None
    ) -> str:
        """
        Get file content from repository.

        Args:
            owner: Repository owner
            repo: Repository name
            path: File path
            ref: Git reference

        Returns:
            File content as string
        """
        await self._ensure_session()

        url = f"{self.base_url}/repos/{owner}/{repo}/contents/{path}"
        params = {}
        if ref:
            params["ref"] = ref

        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("encoding") == "base64":
                        return base64.b64decode(data["content"]).decode("utf-8")
                    else:
                        return data["content"]
                elif response.status == 404:
                    raise ExternalServiceException(f"File {path} not found in {owner}/{repo}")
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def download_repository_archive(
        self,
        owner: str,
        repo: str,
        ref: Optional[str] = None
    ) -> bytes:
        """
        Download repository as ZIP archive.

        Args:
            owner: Repository owner
            repo: Repository name
            ref: Git reference

        Returns:
            ZIP archive content as bytes
        """
        await self._ensure_session()

        url = f"{self.base_url}/repos/{owner}/{repo}/zipball"
        params = {}
        if ref:
            params["ref"] = ref

        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    return await response.read()
                elif response.status == 404:
                    raise ExternalServiceException(f"Repository {owner}/{repo} not found")
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def get_repository_languages(self, owner: str, repo: str) -> Dict[str, int]:
        """
        Get repository language statistics.

        Args:
            owner: Repository owner
            repo: Repository name

        Returns:
            Dictionary of language to bytes
        """
        await self._ensure_session()

        url = f"{self.base_url}/repos/{owner}/{repo}/languages"

        try:
            async with self.session.get(url) as response:
                if response.status == 200:
                    return await response.json()
                elif response.status == 404:
                    raise ExternalServiceException(f"Repository {owner}/{repo} not found")
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def search_repositories(
        self,
        query: str,
        language: Optional[str] = None,
        sort: str = "stars",
        order: str = "desc",
        per_page: int = 30
    ) -> Dict[str, Any]:
        """
        Search for repositories.

        Args:
            query: Search query
            language: Programming language filter
            sort: Sort field
            order: Sort order
            per_page: Results per page

        Returns:
            Search results
        """
        await self._ensure_session()

        url = f"{self.base_url}/search/repositories"
        params = {
            "q": query,
            "sort": sort,
            "order": order,
            "per_page": min(per_page, 100)  # GitHub API limit
        }

        if language:
            params["q"] += f" language:{language}"

        try:
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def get_rate_limit(self) -> Dict[str, Any]:
        """
        Get current rate limit status.

        Returns:
            Rate limit information
        """
        await self._ensure_session()

        url = f"{self.base_url}/rate_limit"

        try:
            async with self.session.get(url) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    raise ExternalServiceException(f"GitHub API error: {response.status}")

        except aiohttp.ClientError as e:
            logger.error(f"GitHub API request failed: {e}")
            raise ExternalServiceException(f"GitHub API request failed: {e}")

    async def is_repository_accessible(self, owner: str, repo: str) -> bool:
        """
        Check if repository is accessible.

        Args:
            owner: Repository owner
            repo: Repository name

        Returns:
            True if accessible, False otherwise
        """
        try:
            await self.get_repository_info(owner, repo)
            return True
        except ExternalServiceException:
            return False
