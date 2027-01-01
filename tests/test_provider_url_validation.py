# -*- coding: utf-8 -*-
import pytest
from CORE.provider_adapter import validate_provider_url


def test_validate_provider_url_blocks_metadata():
    with pytest.raises(ValueError):
        validate_provider_url('http://169.254.169.254/latest', allow_local_http=True)


def test_validate_provider_url_allows_localhost_http():
    assert validate_provider_url('http://127.0.0.1:11434', allow_local_http=True) == 'http://127.0.0.1:11434'


def test_validate_provider_url_blocks_private_remote_by_default():
    with pytest.raises(ValueError):
        validate_provider_url('https://192.168.1.10/v1')


def test_validate_provider_url_requires_https_for_public():
    with pytest.raises(ValueError):
        validate_provider_url('http://example.com/v1')
