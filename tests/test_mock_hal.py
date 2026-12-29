"""MockHAL behaviour - monitor toggle, injection reporting."""
from seine.hal.base import Adapter
from seine.hal.mock import MockHAL


def test_default_adapter_is_capable():
    hal = MockHAL()
    adapters = hal.list_adapters()
    assert len(adapters) == 1
    assert adapters[0].supports_injection


def test_monitor_mode_toggle():
    hal = MockHAL()
    a = hal.list_adapters()[0]
    hal.start_monitor(a)
    assert a.mode == "monitor"
    assert a.iface == "wlan0mon"
    hal.stop_monitor(a)
    assert a.mode == "managed"
    assert a.iface == "wlan0"


def test_injection_flag_respected():
    hal = MockHAL([Adapter(name="wlan1", supports_monitor=True, supports_injection=False)])
    assert hal.test_injection(hal.list_adapters()[0]) is False
