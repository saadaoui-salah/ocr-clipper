"""Colorful logging utility for better terminal output."""

import logging
import sys
import os
import re

# ANSI color codes
class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    
    # Foreground colors
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    
    # Bright foreground colors
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"
    
    # Background colors
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"
    BG_MAGENTA = "\033[45m"
    BG_CYAN = "\033[46m"
    
    # 256-color palette
    ORANGE = "\033[38;5;208m"
    LIME = "\033[38;5;154m"
    PURPLE = "\033[38;5;135m"
    PINK = "\033[38;5;205m"


# Regex pattern to strip ANSI codes
ANSI_ESCAPE_PATTERN = re.compile(r'\x1b\[[0-9;]*m')


def strip_ansi_codes(text):
    """Remove ANSI escape codes from text."""
    return ANSI_ESCAPE_PATTERN.sub('', text)


class ColorfulFormatter(logging.Formatter):
    """Custom formatter with colorful output for console."""
    
    LEVEL_COLORS = {
        'DEBUG': Colors.CYAN,
        'INFO': Colors.GREEN,
        'WARNING': Colors.YELLOW,
        'ERROR': Colors.RED,
        'CRITICAL': Colors.BRIGHT_RED,
    }
    
    def format(self, record):
        # Add color to level name
        level_name = record.levelname
        if level_name in self.LEVEL_COLORS:
            colored_level = f"{self.LEVEL_COLORS[level_name]}{level_name}{Colors.RESET}"
            record.levelname = colored_level
        
        # Format message
        result = super().format(record)
        return result


class PlainFormatter(logging.Formatter):
    """Formatter that strips ANSI codes for file output."""
    
    def format(self, record):
        # First, format normally
        result = super().format(record)
        # Then strip ANSI codes
        return strip_ansi_codes(result)


def setup_colorful_logging(name=None, level=logging.INFO, log_file=None):
    """
    Setup colorful logging configuration.
    
    Args:
        name: Logger name (None for root logger)
        level: Logging level
        log_file: Optional file to also log to (without colors)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Create a UTF-8 wrapped stdout to avoid Windows cp1252 encode errors
    try:
        import io
        safe_stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    except Exception:
        safe_stdout = sys.stdout

    # Console handler with colors (only for stdout)
    console_handler = logging.StreamHandler(safe_stdout)
    console_handler.setLevel(level)
    
    # Colorful formatter for console
    colorful_fmt = ColorfulFormatter(
        fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(colorful_fmt)
    logger.addHandler(console_handler)
    
    # File handler without colors
    if log_file:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(log_file)) or '.', exist_ok=True)
        except:
            pass
        
        # File handler without colors, force UTF-8 encoding
        try:
            file_handler = logging.FileHandler(log_file, encoding='utf-8')
        except TypeError:
            # Older Python might not support encoding kwarg, fallback
            file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)
        plain_fmt = PlainFormatter(
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(plain_fmt)
        logger.addHandler(file_handler)
    
    return logger


def log_success(logger, message):
    """Log a success message with green color."""
    logger.info(f"{Colors.BRIGHT_GREEN}✓{Colors.RESET} {message}")


def log_error(logger, message, exception=None):
    """Log an error message with red color."""
    msg = f"{Colors.BRIGHT_RED}✗{Colors.RESET} {message}"
    if exception:
        logger.error(f"{msg}\n{exception}")
    else:
        logger.error(msg)


def log_warning(logger, message):
    """Log a warning message with yellow color."""
    logger.warning(f"{Colors.YELLOW}⚠{Colors.RESET} {message}")


def log_info(logger, message, color=None):
    """Log an info message with optional color."""
    if color:
        logger.info(f"{color}{message}{Colors.RESET}")
    else:
        logger.info(message)


def log_progress(logger, current, total, label=""):
    """Log progress with progress bar."""
    percent = 100 * current / total if total > 0 else 0
    bar_length = 30
    filled = int(bar_length * current // total) if total > 0 else 0
    bar = "█" * filled + "░" * (bar_length - filled)
    
    status_color = Colors.GREEN if percent >= 75 else Colors.YELLOW if percent >= 50 else Colors.ORANGE
    logger.info(
        f"{label} {status_color}[{bar}]{Colors.RESET} {percent:6.2f}% ({current}/{total})"
    )


def log_highlight(logger, message, bg_color=None):
    """Log a highlighted message."""
    if bg_color is None:
        bg_color = Colors.BG_CYAN
    logger.info(f"{bg_color}{Colors.BLACK}{message}{Colors.RESET}")


def log_section(logger, title):
    """Log a section header."""
    line = "=" * 70
    logger.info(f"{Colors.CYAN}{line}{Colors.RESET}")
    logger.info(f"{Colors.BRIGHT_CYAN}{title.center(70)}{Colors.RESET}")
    logger.info(f"{Colors.CYAN}{line}{Colors.RESET}")


def log_frame_info(logger, frame_num, total_frames, kills_found, timestamp, fps=None):
    """Log frame processing information with colors."""
    color = Colors.GREEN if kills_found == 0 else Colors.BRIGHT_YELLOW if kills_found == 1 else Colors.BRIGHT_RED
    
    info = f"Frame {Colors.CYAN}{frame_num}{Colors.RESET}/{total_frames}"
    if fps:
        info += f" @ {Colors.BLUE}{fps:.1f}fps{Colors.RESET}"
    info += f" | Time: {Colors.MAGENTA}{timestamp:.2f}s{Colors.RESET}"
    info += f" | Kills: {color}{kills_found}{Colors.RESET}"
    
    logger.info(info)


def log_detection(logger, detection_text, confidence, timestamp, zone):
    """Log an OCR detection with color based on confidence."""
    if confidence > 0.8:
        conf_color = Colors.BRIGHT_GREEN
    elif confidence > 0.6:
        conf_color = Colors.YELLOW
    else:
        conf_color = Colors.ORANGE
    
    logger.info(
        f"Detection: {Colors.CYAN}\"{detection_text}\"{Colors.RESET} "
        f"| Confidence: {conf_color}{confidence:.2f}{Colors.RESET} "
        f"| Zone: {Colors.BLUE}{zone}{Colors.RESET} "
        f"| Time: {Colors.MAGENTA}{timestamp:.2f}s{Colors.RESET}"
    )


def log_kill_event(logger, event, event_num, total_events):
    """Log a detected kill event."""
    logger.info(
        f"{Colors.BRIGHT_GREEN}[KILL #{event_num}/{total_events}]{Colors.RESET} "
        f"Time: {Colors.MAGENTA}{event.timestamp:.2f}s{Colors.RESET} | "
        f"Type: {Colors.BRIGHT_YELLOW}{event.kill_type.upper()}{Colors.RESET} | "
        f"Text: {Colors.CYAN}\"{event.detected_text}\"{Colors.RESET} | "
        f"Confidence: {Colors.GREEN}{event.confidence:.2f}{Colors.RESET}"
    )


def log_batch_info(logger, batch_num, batch_size, total_events):
    """Log batch processing information."""
    logger.info(
        f"Processing batch {Colors.BLUE}#{batch_num}{Colors.RESET} "
        f"({Colors.CYAN}{batch_size}{Colors.RESET} frames) | "
        f"Events found: {Colors.BRIGHT_YELLOW}{total_events}{Colors.RESET}"
    )

