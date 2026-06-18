import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from playwright.sync_api import Page

from src.job_manager.indeed.authenticator_indeed import IndeedAuthenticator


@pytest.fixture
def mock_page():
    page = MagicMock(spec=Page)
    page.url = "https://secure.indeed.com/account/login"
    page.goto = AsyncMock()
    page.locator = MagicMock()
    return page


@pytest.fixture
def authenticator(mock_page):
    auth = IndeedAuthenticator(page=mock_page)
    auth.email = "test@example.com"
    auth.password = None
    return auth


@pytest.mark.asyncio
async def test_enter_credentials_fills_email(mocker, authenticator):
    # Mock find_element_safely to return None for overlays
    mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.find_element_safely",
        return_value=None
    )
    # Mock safe_fill to succeed
    mock_safe_fill = mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.safe_fill",
        return_value=True
    )
    # Mock async_pause
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)
    # Mock input to simulate user pressing Enter
    mocker.patch("builtins.input", return_value="")

    result = await authenticator.enter_credentials()
    assert result is True
    # Should have called safe_fill for email selectors
    assert mock_safe_fill.called


@pytest.mark.asyncio
async def test_dismiss_overlays_calls_click(mocker, authenticator):
    mock_element = MagicMock()
    mock_element.click = AsyncMock()
    mock_find = mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.find_element_safely",
        return_value=mock_element
    )
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)

    await authenticator._dismiss_overlays()
    assert mock_find.called
    assert mock_element.click.called


@pytest.mark.asyncio
async def test_check_login_success_authenticated(mocker, authenticator):
    # Simulate successful URL
    authenticator.page.url = "https://www.indeed.com/jobs"
    mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.find_element_safely",
        return_value=None  # No sign-in button -> logged in
    )
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)

    result = await authenticator.check_login_success()
    assert result is True


@pytest.mark.asyncio
async def test_check_login_success_fails_on_error(mocker, authenticator):
    # Simulate login page with error
    authenticator.page.url = "https://secure.indeed.com/account/login"
    mock_locator = MagicMock()
    mock_locator.count.return_value = 1
    mock_locator.first.text_content.return_value = "Invalid credentials"
    authenticator.page.locator.return_value = mock_locator
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)

    # Since we are inside a loop, we need to break after one iteration?
    # To simplify, we patch the loop to run only once
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)
    # Force the method to return False after first iteration by patching the loop
    # Actually the method will run through all 30 iterations unless break. But the error detection happens immediately.
    # We'll just check that it returns False
    result = await authenticator.check_login_success()
    assert result is False


@pytest.mark.asyncio
async def test_enter_credentials_retries_email_fill(mocker, authenticator):
    # On first call to safe_fill returns False, second returns True
    mock_safe_fill = mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.safe_fill",
        side_effect=[False, True]
    )
    mocker.patch(
        "src.job_manager.indeed.authenticator_indeed.find_element_safely",
        return_value=None
    )
    mocker.patch("src.job_manager.indeed.authenticator_indeed.async_pause", return_value=None)
    mocker.patch("builtins.input", return_value="")

    result = await authenticator.enter_credentials()
    assert result is True
    assert mock_safe_fill.call_count >= 2
