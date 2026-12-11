"""ALLOW_DEMO_AUTH ปิดเสมอบน Azure (รอบ ฉ · 01 §9 ข้อ 21)"""
from app.shared.config import demo_auth_allowed


def test_demo_auth_follows_setting_locally():
    assert demo_auth_allowed({"ALLOW_DEMO_AUTH": "true"}) is True
    assert demo_auth_allowed({"ALLOW_DEMO_AUTH": "1"}) is True
    assert demo_auth_allowed({"ALLOW_DEMO_AUTH": "false"}) is False
    assert demo_auth_allowed({}) is False


def test_demo_auth_forced_off_on_azure():
    env = {"ALLOW_DEMO_AUTH": "true", "WEBSITE_SITE_NAME": "edugen-backend"}
    assert demo_auth_allowed(env) is False
    assert demo_auth_allowed({"WEBSITE_SITE_NAME": "edugen-backend"}) is False
