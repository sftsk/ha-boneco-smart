"""LAN validation, real HA setup/services, and disconnect recovery."""
from unittest.mock import patch

import pytest
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.boneco_smart.client import BonecoClient, BonecoError


@pytest.mark.parametrize("values", [
    {}, {"1": 1}, {"105": 53}, {"105": True}, {"105": float("nan")},
    {"105": 75}, {"106": 1.5}, {"106": -1}, {"104": "Unknown"}, {"11": True},
    {"116": False}, {"116": 1},
])
def test_invalid_commands_never_touch_device(device, credentials, values):
    client = BonecoClient(**credentials)
    with pytest.raises(ValueError):
        client.write(values)
    assert device.commands == []
    assert device.closed == 0


def test_invalid_status_and_socket_cleanup(device, credentials):
    client = BonecoClient(**credentials)
    device.response = {"Error": "Wrong key", "Err": "914"}
    with pytest.raises(BonecoError):
        client.read()
    assert device.closed == 1
    device.fail = True
    with pytest.raises(BonecoError):
        client.read()
    with pytest.raises(BonecoError):
        client.write({"1": False})
    assert device.closed == 3


async def setup_entry(hass, credentials):
    entry = MockConfigEntry(domain="boneco_smart", title="BONECO SMART",
                            unique_id=credentials["device_id"], data=credentials)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_controls_and_recovery(hass, device, credentials):
    entry = await setup_entry(hass, credentials)
    humidifier = "humidifier.boneco_smart"
    function = "select.boneco_smart_function"
    fan = "number.boneco_smart_fan_level"
    state = hass.states.get(humidifier)
    assert state.state == "on"
    assert state.attributes["humidity"] == 50
    assert state.attributes["current_humidity"] == 59
    assert state.attributes["mode"] == "Baby"
    assert state.attributes["target_humidity_step"] == 5
    assert hass.states.get(function).state == "Hybrid"
    assert hass.states.get(fan).state == "0"
    assert hass.states.get("sensor.boneco_smart_temperature").state == "21.7"
    assert hass.states.get("sensor.boneco_smart_humidity").state == "59.0"
    quality = hass.states.get("sensor.boneco_smart_air_quality_level")
    assert quality.state == "0.0"
    assert "device_class" not in quality.attributes
    assert device.commands == []

    async def call(domain, service, entity_id, **data):
        await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True)
        await hass.async_block_till_done()

    await call("humidifier", "set_humidity", humidifier, humidity=55)
    await call("humidifier", "set_mode", humidifier, mode="Sleep")
    await call("select", "select_option", function, option="Purifier")
    await call("number", "set_value", fan, value=3)
    await call("humidifier", "turn_off", humidifier)
    await call("humidifier", "turn_on", humidifier)
    assert device.commands == [
        {"105": 55}, {"104": "Sleep"}, {"3": "Purifier"},
        {"104": "Custom", "106": 3}, {"1": False}, {"1": True},
    ]
    assert hass.states.get(humidifier).attributes["mode"] == "Custom"
    assert hass.states.get(fan).state == "3"
    with pytest.raises(ServiceValidationError):
        await call("humidifier", "set_humidity", humidifier, humidity=53)
    assert len(device.commands) == 6

    device.fail = True
    with pytest.raises(HomeAssistantError):
        await call("humidifier", "turn_off", humidifier)
    assert hass.states.get(humidifier).state == STATE_UNAVAILABLE
    device.fail = False
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(humidifier).state == "on"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_w400_without_air_quality(hass, device, credentials):
    del device.response["dps"]["118"]
    entry = await setup_entry(hass, credentials)
    humidifier = "humidifier.boneco_smart"
    assert hass.states.get("sensor.boneco_smart_air_quality_level").state == STATE_UNKNOWN
    assert hass.states.get("sensor.boneco_smart_humidity").state == "59.0"

    await hass.services.async_call(
        "humidifier", "set_humidity", {ATTR_ENTITY_ID: humidifier, "humidity": 55},
        blocking=True,
    )
    assert device.commands == [{"105": 55}]
    assert hass.states.get(humidifier).attributes["humidity"] == 55
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_existing_h700_entity_id_is_preserved(hass, device, credentials):
    er.async_get(hass).async_get_or_create(
        "humidifier", "boneco_smart", f"{credentials['device_id']}_humidifier",
        suggested_object_id="boneco_h700_smart",
    )
    entry = await setup_entry(hass, credentials)
    assert hass.states.get("humidifier.boneco_h700_smart").state == "on"
    assert hass.states.get("humidifier.boneco_smart") is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_maintenance_alerts(hass, device, credentials):
    entry = await setup_entry(hass, credentials)
    low_water = 'binary_sensor.boneco_smart_low_water'
    needs_cleaning = 'binary_sensor.boneco_smart_needs_cleaning'
    dps = device.response['dps']

    def states():
        return hass.states.get(low_water).state, hass.states.get(needs_cleaning).state

    assert states() == ('off', 'off')

    for fault, reminder, expected in (
        (16, 8, ('on', 'off')),   # No water and cleaning mode
        (64, 4, ('off', 'on')),  # Change water and cleaning reminder
        (80, 12, ('on', 'on')),  # Both alerts alongside other flags
        (0, 0, ('off', 'off')),
    ):
        dps.update({'22': fault, '108': reminder})
        await entry.runtime_data.async_refresh()
        assert states() == expected

    del dps['22']
    dps['108'] = True
    await entry.runtime_data.async_refresh()
    assert states() == (STATE_UNKNOWN, STATE_UNKNOWN)
    assert hass.states.get('sensor.boneco_smart_temperature').state == '21.7'
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow(hass, device, credentials):
    flow = await hass.config_entries.flow.async_init("boneco_smart", context={"source": "user"})
    assert flow["type"] == FlowResultType.FORM
    bad = {**credentials, "local_key": "short"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], bad)
    assert flow["errors"] == {"base": "invalid_input"}
    device.fail = True
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], credentials)
    assert flow["errors"] == {"base": "cannot_connect"}
    device.fail = False
    with patch("custom_components.boneco_smart.async_setup_entry", return_value=True):
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], credentials)
        await hass.async_block_till_done()
    assert flow["type"] == FlowResultType.CREATE_ENTRY
    assert flow["data"] == credentials
    flow = await hass.config_entries.flow.async_init("boneco_smart", context={"source": "user"}, data=credentials)
    assert flow["type"] == FlowResultType.ABORT
    assert flow["reason"] == "already_configured"


async def test_failed_first_poll_retries(hass, device, credentials):
    device.fail = True
    entry = MockConfigEntry(domain="boneco_smart", data=credentials)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state.name == "SETUP_RETRY"


async def test_intermediate_humidity_targets(hass, device, credentials):
    dps = device.response["dps"]
    dps["105"] = 47
    entry = await setup_entry(hass, credentials)
    humidifier = "humidifier.boneco_smart"
    assert hass.states.get(humidifier).attributes["humidity"] == 47
    dps["105"] = 53
    await entry.runtime_data.async_refresh()
    assert hass.states.get(humidifier).attributes["humidity"] == 53
    assert hass.states.get("sensor.boneco_smart_humidity").state == "59.0"
    assert device.commands == []
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("target", [29, 71, 47.5, True, "47", float("nan")])
def test_invalid_target_status(device, credentials, target):
    device.response["dps"]["105"] = target
    with pytest.raises(BonecoError):
        BonecoClient(**credentials).read()


async def test_reset_cleaning(hass, device, credentials):
    dps = device.response["dps"]
    dps["108"] = 4
    entry = await setup_entry(hass, credentials)
    button = "button.boneco_smart_reset_cleaning"
    assert device.commands == []
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: button}, blocking=True)
    assert device.commands == [{"116": True}]
    # Keep the reminder on until the device confirms the reset.
    reminder = "binary_sensor.boneco_smart_needs_cleaning"
    assert hass.states.get(reminder).state == "on"
    dps["108"] = 0
    del dps["116"]
    await entry.runtime_data.async_refresh()
    assert hass.states.get(reminder).state == "off"
    assert hass.states.get(button).state == STATE_UNAVAILABLE
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("reset", [None, 0])
async def test_unsupported_cleaning_reset(hass, device, credentials, reset):
    dps = device.response["dps"]
    if reset is None:
        del dps["116"]
    else:
        dps["116"] = reset
    entry = await setup_entry(hass, credentials)
    assert hass.states.get("button.boneco_smart_reset_cleaning") is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("offline", [False, True])
async def test_reconfigure_address(hass, device, credentials, offline):
    device.fail = offline
    entry = MockConfigEntry(domain="boneco_smart", unique_id=credentials["device_id"],
                            title="Bedroom", data=credentials)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id) is not offline
    assert entry.supports_reconfigure
    await hass.async_block_till_done()
    entity_id = "humidifier.boneco_smart"
    if not offline:
        assert hass.states.get(entity_id).state == "on"

    flow = await hass.config_entries.flow.async_init(
        "boneco_smart", context={"source": "reconfigure", "entry_id": entry.entry_id},
    )
    assert flow["step_id"] == "reconfigure"
    assert flow["data_schema"]({}) == {"host": credentials["host"]}
    assert list(flow["data_schema"].schema) == ["host"]

    async def submit(host):
        return await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": host})

    flow = await submit("   ")
    assert flow["errors"] == {"host": "invalid_host"}
    device.fail = True
    flow = await submit("192.0.2.99")
    assert flow["errors"] == {"base": "cannot_reconnect"}
    assert entry.data == credentials

    device.fail = False
    with patch("tinytuya.Device", return_value=device) as connect:
        flow = await submit(" 192.0.2.42 ")
        await hass.async_block_till_done()
    assert flow["reason"] == "reconfigure_successful"
    assert [call.args for call in connect.call_args_list] == [
        (credentials["device_id"], "192.0.2.42", credentials["local_key"])
    ] * 2  # Validation and entry reload
    assert entry.data == {**credentials, "host": "192.0.2.42"}
    assert entry.title == "Bedroom"
    assert entry.unique_id == credentials["device_id"]
    assert hass.config_entries.async_entries("boneco_smart") == [entry]
    assert hass.states.get(entity_id).state == "on"
    assert device.commands == []
    assert await hass.config_entries.async_unload(entry.entry_id)
