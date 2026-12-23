import os

import pytest


def pytest_addoption(parser):
    parser.addoption("--radar-port", default=os.environ.get("RADAR_PORT"), help="XE125 seri portu")


def pytest_configure(config):
    config.addinivalue_line("markers", "hardware: gerçek XE125 kartı gerektirir")
    config.addinivalue_line("markers", "recording: data/ altında gerçek kayıt gerektirir")


@pytest.fixture(scope="session")
def radar_port(request):
    port = request.config.getoption("--radar-port")
    if not port:
        pytest.skip("radar portu verilmedi (--radar-port ya da RADAR_PORT)")
    return port
