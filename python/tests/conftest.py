"""Ledgers written by tests are temporary: keep them out of the user's anchor directory."""
import os

os.environ.pop("USIR_STATE_LEDGER_ANCHOR_DIR", None)
