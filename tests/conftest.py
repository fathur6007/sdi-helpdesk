import pytest

from app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app({"APP_ENV": "test", "DATABASE_PATH": str(tmp_path / "test.db"),
                      "APP_VERSION": "test", "GIT_SHA": "testsha"})
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture()
def faulty_client(tmp_path):
    app = create_app({"APP_ENV": "test", "DATABASE_PATH": str(tmp_path / "f.db"), "FAULT_MODE": "business_503"})
    return app.test_client()
