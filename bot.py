"""
Telegram Bot - User Account and Session Management
This module handles Telegram bot registration and user session management.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple
from telegram import Update, User as TelegramUser
from telegram.ext import Application, ContextTypes, CommandHandler, MessageHandler, filters
from telegram.error import TelegramError

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


class UserSession:
    """Manages individual user session data."""
    
    def __init__(self, user_id: int, username: str, first_name: str):
        self.user_id = user_id
        self.username = username
        self.first_name = first_name
        self.created_at = datetime.utcnow()
        self.last_active = datetime.utcnow()
        self.session_token = self._generate_token()
        self.is_authenticated = False
        self.metadata = {}
    
    def _generate_token(self) -> str:
        """Generate a unique session token."""
        import hashlib
        token_data = f"{self.user_id}{self.created_at.isoformat()}"
        return hashlib.sha256(token_data.encode()).hexdigest()
    
    def update_activity(self) -> None:
        """Update last activity timestamp."""
        self.last_active = datetime.utcnow()
    
    def is_expired(self, timeout_minutes: int = 30) -> bool:
        """Check if session has expired."""
        expiry_time = self.last_active + timedelta(minutes=timeout_minutes)
        return datetime.utcnow() > expiry_time
    
    def to_dict(self) -> dict:
        """Convert session to dictionary."""
        return {
            'user_id': self.user_id,
            'username': self.username,
            'first_name': self.first_name,
            'created_at': self.created_at.isoformat(),
            'last_active': self.last_active.isoformat(),
            'is_authenticated': self.is_authenticated,
            'metadata': self.metadata
        }


class UserAccountManager:
    """Manages user accounts and sessions."""
    
    def __init__(self):
        self.users: Dict[int, UserSession] = {}
        self.sessions: Dict[str, UserSession] = {}
    
    def register_user(self, user_id: int, username: str, first_name: str) -> UserSession:
        """Register a new user or return existing session."""
        if user_id in self.users:
            session = self.users[user_id]
            session.update_activity()
            return session
        
        session = UserSession(user_id, username, first_name)
        self.users[user_id] = session
        self.sessions[session.session_token] = session
        logger.info(f"User registered: {user_id} (@{username})")
        return session
    
    def authenticate_user(self, user_id: int) -> bool:
        """Mark user as authenticated."""
        if user_id in self.users:
            self.users[user_id].is_authenticated = True
            self.users[user_id].update_activity()
            logger.info(f"User authenticated: {user_id}")
            return True
        return False
    
    def get_session(self, user_id: int) -> Optional[UserSession]:
        """Get user session by user ID."""
        if user_id in self.users:
            session = self.users[user_id]
            if not session.is_expired():
                session.update_activity()
                return session
            else:
                logger.warning(f"Session expired for user: {user_id}")
                self._remove_session(user_id)
        return None
    
    def _remove_session(self, user_id: int) -> None:
        """Remove user session."""
        if user_id in self.users:
            session = self.users.pop(user_id)
            if session.session_token in self.sessions:
                del self.sessions[session.session_token]
            logger.info(f"Session removed for user: {user_id}")
    
    def get_all_active_users(self) -> list:
        """Get all active user sessions."""
        active_users = []
        for user_id, session in list(self.users.items()):
            if not session.is_expired():
                active_users.append(session.to_dict())
            else:
                self._remove_session(user_id)
        return active_users
    
    def cleanup_expired_sessions(self) -> int:
        """Remove all expired sessions and return count."""
        expired_count = 0
        for user_id in list(self.users.keys()):
            if self.users[user_id].is_expired():
                self._remove_session(user_id)
                expired_count += 1
        return expired_count


class TelegramBot:
    """Telegram bot for user account and session management."""
    
    def __init__(self, token: str):
        self.token = token
        self.account_manager = UserAccountManager()
        self.application: Optional[Application] = None
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command - register user."""
        user: TelegramUser = update.effective_user
        
        try:
            session = self.account_manager.register_user(
                user_id=user.id,
                username=user.username or "unknown",
                first_name=user.first_name or "User"
            )
            
            welcome_message = (
                f"Welcome, {user.first_name}! 👋\n\n"
                f"Your account has been registered.\n"
                f"Session ID: `{session.session_token[:16]}...`\n\n"
                f"Available commands:\n"
                f"/status - Check account status\n"
                f"/authenticate - Authenticate your account\n"
                f"/info - View your information\n"
                f"/logout - End your session"
            )
            
            await update.message.reply_text(welcome_message, parse_mode='Markdown')
            logger.info(f"Start command executed by user: {user.id}")
            
        except TelegramError as e:
            logger.error(f"Error in start_command: {e}")
            await update.message.reply_text("An error occurred. Please try again.")
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /status command - show account status."""
        user_id = update.effective_user.id
        session = self.account_manager.get_session(user_id)
        
        if not session:
            await update.message.reply_text("❌ No active session found. Use /start to register.")
            return
        
        status_message = (
            f"📊 Account Status\n\n"
            f"Name: {session.first_name}\n"
            f"Username: @{session.username}\n"
            f"Authenticated: {'✅ Yes' if session.is_authenticated else '❌ No'}\n"
            f"Created: {session.created_at.strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
            f"Last Active: {session.last_active.strftime('%Y-%m-%d %H:%M:%S')} UTC"
        )
        
        await update.message.reply_text(status_message)
    
    async def authenticate_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /authenticate command - authenticate user."""
        user_id = update.effective_user.id
        
        if self.account_manager.authenticate_user(user_id):
            await update.message.reply_text(
                "✅ Your account has been authenticated successfully!"
            )
            logger.info(f"User authenticated: {user_id}")
        else:
            await update.message.reply_text(
                "❌ Authentication failed. Use /start to register first."
            )
    
    async def info_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /info command - show user information."""
        user_id = update.effective_user.id
        session = self.account_manager.get_session(user_id)
        
        if not session:
            await update.message.reply_text("❌ No active session found. Use /start to register.")
            return
        
        info_message = (
            f"ℹ️ User Information\n\n"
            f"User ID: `{session.user_id}`\n"
            f"Session Token: `{session.session_token[:32]}...`\n"
            f"Is Authenticated: {session.is_authenticated}\n"
            f"Session Metadata: {session.metadata if session.metadata else 'None'}"
        )
        
        await update.message.reply_text(info_message, parse_mode='Markdown')
    
    async def logout_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /logout command - end user session."""
        user_id = update.effective_user.id
        session = self.account_manager.get_session(user_id)
        
        if session:
            self.account_manager._remove_session(user_id)
            await update.message.reply_text(
                "👋 You have been logged out. Your session has ended.\n"
                "Use /start to begin a new session."
            )
            logger.info(f"User logged out: {user_id}")
        else:
            await update.message.reply_text("❌ No active session to logout from.")
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command - show available commands."""
        help_message = (
            "🤖 Bot Commands\n\n"
            "/start - Register and create a new session\n"
            "/status - Check your account status\n"
            "/authenticate - Authenticate your account\n"
            "/info - View your session information\n"
            "/logout - End your session\n"
            "/help - Show this help message"
        )
        await update.message.reply_text(help_message)
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle regular messages."""
        user_id = update.effective_user.id
        session = self.account_manager.get_session(user_id)
        
        if not session:
            await update.message.reply_text(
                "👋 Please use /start to register first."
            )
            return
        
        await update.message.reply_text(
            "I received your message! Use /help to see available commands."
        )
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle errors in the bot."""
        logger.error(f"Update {update} caused error {context.error}")
    
    def setup_handlers(self) -> None:
        """Register command and message handlers."""
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(CommandHandler("status", self.status_command))
        self.application.add_handler(CommandHandler("authenticate", self.authenticate_command))
        self.application.add_handler(CommandHandler("info", self.info_command))
        self.application.add_handler(CommandHandler("logout", self.logout_command))
        self.application.add_handler(CommandHandler("help", self.help_command))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        self.application.add_error_handler(self.error_handler)
    
    async def post_init(self, application: Application) -> None:
        """Post initialization callback."""
        logger.info("Bot initialized successfully")
    
    def initialize(self) -> None:
        """Initialize the bot application."""
        self.application = Application.builder().token(self.token).post_init(self.post_init).build()
        self.setup_handlers()
        logger.info("Bot handlers registered")
    
    def start(self) -> None:
        """Start the bot polling."""
        if not self.application:
            raise RuntimeError("Bot not initialized. Call initialize() first.")
        
        logger.info("Bot starting polling...")
        self.application.run_polling()
    
    async def stop(self) -> None:
        """Stop the bot."""
        if self.application:
            await self.application.stop()
            logger.info("Bot stopped")


def main():
    """Main function to run the bot."""
    import os
    
    # Get bot token from environment variable
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN environment variable is not set")
    
    # Create and start bot
    bot = TelegramBot(bot_token)
    bot.initialize()
    
    try:
        bot.start()
    except KeyboardInterrupt:
        logger.info("Bot interrupted by user")
    except Exception as e:
        logger.error(f"Bot error: {e}")


if __name__ == '__main__':
    main()
