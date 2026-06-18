import asyncio
from typing import Union

from playwright.sync_api import Page

from config.logger_config import logger
from src.job_manager.authenticator import BaseAuthenticator
from src.utils.browser_utils import find_element_safely, safe_click, safe_fill
from src.utils.utils import async_pause


class IndeedAuthenticator(BaseAuthenticator):
    """Class for Indeed login and session management"""

    INDEED_LOGIN_URL = "https://secure.indeed.com/account/login"
    INDEED_HOME_URL = "https://www.indeed.com/?lang=en"

    def __init__(self, page: Union[Page, any] = None):
        super().__init__(page)
        logger.info("Indeed authenticator initialized")

    def set_parameters(self, email: str, password: str = None) -> None:
        logger.info("Setting Indeed Authenticator parameters")
        super().set_parameters(email, password)

    async def is_logged_in(self) -> bool:
        """Check if user is logged into Indeed"""
        try:
            await self.page.goto(self.INDEED_HOME_URL, wait_until="domcontentloaded")
            logger.info("Checking if user is logged into Indeed...")

            current_url = self.page.url
            if "login" in current_url or "signin" in current_url:
                logger.warning("Redirected to login page, user not authorized")
                return False

            account_menu = await find_element_safely(
                self.page, "[data-gnav-element-name='AccountMenu']", timeout=5000
            )
            if account_menu:
                logger.info("Account menu found, user is logged into Indeed")
                return True

            logger.warning("Account menu not found, user is not logged in")
            return False

        except Exception as e:
            logger.error(f"Error checking Indeed authorization status: {e}")
            return False

    async def handle_login(self) -> bool:
        """Navigate to Indeed login and authenticate"""
        logger.info("Navigating to Indeed login page...")
        try:
            await self.page.goto(self.INDEED_LOGIN_URL)
            await async_pause(1, 2)
            return await self.enter_credentials()
        except Exception as e:
            logger.error(f"Error accessing Indeed login: {e}")
            return False

    async def enter_credentials(self) -> bool:
        """Enter email on Indeed login form and wait for manual login completion"""
        logger.info("Entering email in Indeed login form...")
        try:
            # Dismiss any welcome or cookie overlay that might block the email field
            await self._dismiss_overlays()

            # Fill email with retry
            email_filled = False
            email_selectors = ["input[type='email']", "#ifl-InputFormField-email"]
            for selector in email_selectors:
                if await safe_fill(self.page, selector, self.email, wait_for_timeout=2000):
                    email_filled = True
                    break
                # Retry after a short pause
                await async_pause(0.5, 1)
                if await safe_fill(self.page, selector, self.email, wait_for_timeout=2000):
                    email_filled = True
                    break

            if not email_filled:
                logger.error("Failed to fill email field after retry")
                return False
            logger.info("Email entered")

            # Try clicking 'Continue' button if present (common in Indeed login)
            continue_btn = await find_element_safely(
                self.page,
                "button:has-text('Continue'), button[type='submit'], #login-submit-button, button[data-testid='login-submit-button']",
                timeout=5000
            )
            if continue_btn:
                await continue_btn.click()
                logger.info("Clicked Continue/Submit button")
                await async_pause(1, 2)
            else:
                logger.warning("No Continue button found; expecting user to proceed manually")

            logger.info(
                "Email entered. Please complete login manually, then press Enter to continue..."
            )

            await asyncio.get_event_loop().run_in_executor(
                None, input, "Press Enter when login is complete..."
            )

            return await self.check_login_success()

        except Exception as e:
            logger.error(f"Error during Indeed credential entry: {e}")
            return False

    async def _dismiss_overlays(self) -> None:
        """Dismiss any overlays that might block login fields."""
        overlays = [
            "button[aria-label='Accept cookies']",
            "button:has-text('Accept All')",
            "button:has-text('Got it')",
            ".cookies-banner button",
            "#popover-consent-close",
        ]
        for sel in overlays:
            try:
                btn = await find_element_safely(self.page, sel, timeout=2000)
                if btn:
                    await btn.click()
                    logger.debug(f"Dismissed overlay: {sel}")
                    await async_pause(0.5, 1)
            except Exception:
                pass

    async def check_login_success(self) -> bool:
        """Verify successful Indeed login"""
        try:
            for attempt in range(30):
                current_url = self.page.url
                logger.debug(f"Login check attempt {attempt + 1}, current URL: {current_url}")

                success_patterns = [
                    "indeed.com/jobs",
                    "indeed.com/myjobs",
                    "indeed.com/?",
                    "indeed.com/account",
                    "indeed.com/settings/account",
                    "indeed.com/dashboard",
                ]
                if any(pattern in current_url for pattern in success_patterns):
                    # Confirm sign-in button is gone
                    sign_in_btn = await find_element_safely(
                        self.page, "[data-gnav-element-name='SignIn']", timeout=3000
                    )
                    if not sign_in_btn:
                        logger.info("Indeed login successful - reached authenticated page")
                        return True

                if "login" in current_url or "signin" in current_url:
                    error_locator = self.page.locator(".icl-Alert--error, .error-message, [role='alert']")
                    if await error_locator.count() > 0:
                        error_text = await error_locator.first.text_content()
                        if error_text and error_text.strip():
                            logger.error(f"Indeed login error: {error_text.strip()}")
                            return False

                if "/challenge" in current_url or "captcha" in current_url:
                    logger.warning(
                        "Indeed security challenge detected - waiting 60s for resolution"
                    )
                    await async_pause(60, 60)

                await async_pause(1, 2)

            logger.info("Indeed login timeout reached")
            return False

        except Exception as e:
            logger.error(f"Error checking Indeed login success: {e}")
            return False
