"""Vehicle rendering, fetched server-side so VIN-bearing URLs stay private."""

from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiohttp
from homeassistant.components.image import ImageEntity
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN
from .metadata import MEDIA, OPEL, picture


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    url = picture(coordinator.metadata.get("visual"),
                  MEDIA if coordinator.backend == "ssdp" else OPEL)
    if url:
        if coordinator.backend == "ssdp" and url == "https://media.space.awsmpsa.com/uploads/APP/JE/J4U_9V_vulcano.png":
            url = "https://media.space.awsmpsa.com/uploads/APP/JE/JEEP-COMPASS-J4U-ALTITUDE-PHEV-MY26-565x330-VOLCANO-FIGURINE.png"
        if coordinator.backend == "psa":
            parts = urlsplit(url)
            query = parse_qsl(parts.query, keep_blank_values=True)
            query = [(key, "002" if key == "view" and value == "001" else value)
                     for key, value in query]
            url = urlunsplit(parts._replace(query=urlencode(query)))
        async_add_entities([VehicleImage(hass, coordinator.car, url)])


class VehicleImage(ImageEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "vehicle"
    _attr_content_type = "image/png"
    _attr_should_poll = False

    @property
    def suggested_object_id(self):
        """Keep the registry ID independent of the display language."""
        return "vehicle"

    def __init__(self, hass, car, url):
        super().__init__(hass)
        self._url = url
        self._png = None
        self._attr_unique_id = f"{car.vin}_vehicle_image"
        self._attr_device_info = {"identifiers": {(DOMAIN, car.vin)}}
        self._attr_image_last_updated = datetime.now(timezone.utc)

    async def async_image(self):
        if self._png is None:
            try:
                async with async_get_clientsession(self.hass).get(
                    self._url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=12)
                ) as response:
                    if response.status != 200:
                        return None
                    data = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        data.extend(chunk)
                        if len(data) > 5 * 1024 * 1024:
                            return None
                    if data.startswith(b"\x89PNG\r\n\x1a\n"):
                        self._png = bytes(data)
            except (aiohttp.ClientError, TimeoutError):
                return None
        return self._png
