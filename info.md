# Logan City Council

Home Assistant integration for **Logan City Council**, Queensland. Every feed is public and token-free, so you need no API keys, add-ons, or MQTT broker.

## What you get

- **Logan Waste:** Next general waste, recycling, and optional green waste dates, bin day, this week's bins, put-out-tonight binary sensors, and a `Waste collection` calendar.
- **Logan Emergency:** Live QFD bushfire warnings with dynamic map pins, nearest Basin 145 WMIP river water-level gauge, and nearest Logan emergency service facility.
- **Logan Weather & Water:** Nearest Bureau of Meteorology AWS observation (`reg.bom.gov.au`) and Seqwater dam storage levels (Wyaralong, Hinze, Leslie Harrison, Wivenhoe, and Somerset).
- **Logan Planning:** Nearby undecided development applications, active operational works sites, and current-year counts for decided DAs, building works, and plumbing applications.
- **Logan Community:** Nearest Logan library branch (with opening hours) and nearest active park (excluding cemeteries).
- **Logan Property Profile:** Council division, suburb, plan area, LPS2015 planning zone (with TLPI 1/2026), precinct, and hazard or environmental overlays.
- **Logan Holidays:** Queensland public holidays, state school holidays, and a combined `QLD holidays` calendar.

## Setup

After installing through HACS and restarting Home Assistant, open **Settings > Devices & Services > Add integration** and select **Logan City Council**.

Pick a Home Assistant zone and optional waste address, or leave the address blank to auto-detect from zone coordinates. You can adjust the zone, radii, waste address, and polling intervals at any time under **Configure** or **Reconfigure**.

See [README.rst](https://github.com/belikh/ha-logan/blob/main/README.rst) for automation examples, development commands, and notes on removed or unavailable upstream feeds.

## Notes

- General waste runs weekly; recycling alternates fortnightly (`Week 1` or `Week 2`). Green waste is opt-in and only appears when `Green_Waste_Week` is set on the property record.
- Public-holiday bin collection shifts are not modelled.
