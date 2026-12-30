"""Test suite di BYTE-SWARMY."""
import os
import tempfile

# Isola il log di sicurezza anche con unittest discovery / GUI test runner.
os.environ.setdefault(
    "BYTE_SWARM_SECURITY_LOG_DIR", tempfile.mkdtemp(prefix="bswarm-tests-sec-"))
