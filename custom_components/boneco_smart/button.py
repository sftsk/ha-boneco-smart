"""Reset the cleaning reminder after maintenance."""
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import BonecoEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if isinstance(coordinator.data.get('116'), bool):
        async_add_entities([BonecoResetCleaning(coordinator)])


class BonecoResetCleaning(BonecoEntity, ButtonEntity):
    _attr_name = 'Reset cleaning'
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = 'mdi:broom'

    def __init__(self, coordinator):
        super().__init__(coordinator, 'reset_cleaning')

    @property
    def available(self):
        return super().available and isinstance(self.coordinator.data.get('116'), bool)

    async def async_press(self):
        await self.coordinator.async_write({'116': True})
