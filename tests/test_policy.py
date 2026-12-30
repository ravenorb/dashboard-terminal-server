import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dashboard_terminal_server"
COMPONENT = ROOT / "custom_components/dashboard_terminal_server"
sys.path.insert(0, str(APP / "app"))
from model import ACTIONS, Screen, options, select_targets, terminal, url


def seed(**fields):
    return terminal(
        {
            "name": "Kitchen",
            "username": "kitchen",
            "dashboard": "/home",
            "group": "house",
            "dashboards": {"Bell": "/bell", "Alarm": "/alarm"},
            **fields,
        }
    )


def test_packaging():
    cfg = yaml.safe_load((APP / "config.yaml").read_text())
    assert cfg["ports"] == {"3389/tcp": 3389}
    assert cfg["panel_admin"] and cfg["ingress"] and not cfg.get("host_network")
    assert options(cfg["options"])["max_sessions"] == 10
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    assert manifest["domain"] == cfg["slug"]
    assert set(yaml.safe_load((COMPONENT / "services.yaml").read_text())) == ACTIONS
    assert "--no-sandbox" not in (APP / "app/agent.py").read_text()
    assert "security_layer=tls" in (APP / "etc/xrdp.ini").read_text()


@pytest.mark.parametrize(
    "bad",
    [
        "//outside",
        "javascript:bad",
        "https://a:b@host",
        "/\\evil",
        "http://",
        "file:///home",
        "",
        "/x\ny",
        1,
    ],
)
def test_urls(bad):
    with pytest.raises(ValueError):
        url(bad)


@pytest.mark.parametrize(
    "patch",
    [
        {"username": "-u"},
        {"username": "../test"},
        {"username": "all"},
        {"timeout": -1},
        {"password": "forbidden"},
        {"dashboards": {"Home": "/wrong"}},
        {"dashboard": "ftp://bad"},
        {"dashboards": {"a": "/same", "b": "/same"}},
    ],
)
def test_terminal_validation(patch):
    with pytest.raises(ValueError):
        seed(**patch)


@pytest.mark.parametrize(
    "patch",
    [
        {"rdp_port": 65536},
        {"session_timeout": 0},
        {"session_timeout": True},
        {"max_sessions": 51},
        {"terminals": [seed(), seed()]},
        {"rdp_host": "a,IP:b"},
        {"ha_url": "/local"},
        {"ha_url": "https://ha.example.com/path"},
        {"rdp_host": "bad..host"},
        {"renderer_limit": 0},
        {"session_memory_mb": -1},
    ],
)
def test_invalid_options(patch):
    with pytest.raises(ValueError):
        options(patch)


def test_targeting():
    inventory = {"kitchen": seed(), "shop": seed(username="shop", group="mts")}

    def select(target, **extra):
        return select_targets(inventory, {"target": target, "action": "refresh", **extra})

    assert select({"username": "shop"}) == ["shop"]
    assert select({"group": "house"}) == ["kitchen"]
    assert select({"all": True}) == ["kitchen", "shop"]
    for bad in [{"all": False}, {}, {"group": "other"}, {"username": "shop", "all": True}]:
        with pytest.raises(ValueError):
            select(bad)
    with pytest.raises(ValueError):
        select({"all": True}, action="navigate", dashboard="https://elsewhere")
    with pytest.raises(ValueError):
        select({"all": True}, action="display_temporary_dashboard", dashboard="Home", duration=0)


def test_stack_and_timeout():
    t = 0
    s = Screen(seed(), lambda: t)
    assert s.observe(True)
    assert not s.observe(True)

    def override(name, priority, duration):
        s.apply(
            "display_temporary_dashboard",
            dict(dashboard=name, priority=priority, duration=duration),
        )

    override("Bell", 2, 30)
    t = 5
    override("Alarm", 9, 12)
    override("Home", 1, 20)
    assert s.current() == "Alarm"
    override("Home", 9, 1)
    assert s.current() == "Home"
    t = 6
    assert s.current() == "Alarm"
    t = 17
    assert s.current() == "Bell"
    s.apply("navigate", {"dashboard": "Alarm"})
    t = 30
    assert s.current() == "Alarm"
    override("Home", 5, 40)
    s.apply("restore_previous_dashboard", {})
    assert s.destination("https://ha") == "https://ha/alarm"
    assert s.observe(False)
    t = 39
    assert not s.expired(10)
    t = 40
    assert s.expired(10)
    s.observe(True)
    assert not s.expired(10)


def test_example():
    cfg = options(yaml.safe_load((ROOT / "examples/options.yaml").read_text()))
    assert len(cfg["terminals"]) == 3
    assert Screen(cfg["terminals"][2]).destination("https://ha") == "https://gncmfg.com/kiosk"
