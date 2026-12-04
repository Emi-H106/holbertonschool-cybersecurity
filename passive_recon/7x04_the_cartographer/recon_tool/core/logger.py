#!/usr/bin/python3
"""Centralized logging for the reconnaissance tool."""

import logging
import sys


def get_logger(name="recon", level=logging.INFO):
    """Return a configured logger writing to stderr."""
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)

        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        handler.setFormatter(formatter)
        logger.addHandler(handler)

    logger.propagate = False

    return logger


def log_action(message, *args):
    """Record an action at info level."""
    get_logger().info(message, *args)


def log_debug(message, *args):
    """Record detailed debugging information."""
    get_logger(level=logging.DEBUG).debug(message, *args)


def log_warning(message, *args):
    """Record a warning or blocked action."""
    get_logger().warning(message, *args)


def log_error(message, *args):
    """Record an error or module failure."""
    get_logger().error(message, *args)
