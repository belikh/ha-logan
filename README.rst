.. raw:: html

   <p align="right">
     <picture>
       <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-dark.svg">
       <img alt="jupiter.au" src="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-light.svg" width="260">
     </picture>
   </p>

   <h1>Logan City Council</h1>

.. meta::
   :description: Home Assistant integration for Logan City Council, Queensland. Public, token-free feeds for waste calendars, QFD bushfire warnings, WMIP river gauges, BoM observations, Seqwater dams, development applications, LPS2015 overlays, libraries, parks, and Queensland holidays.

Home Assistant integration for **Logan City Council**, Queensland. Every feed is public and token-free, so you need no API keys, add-ons, or MQTT broker.

`Install`_ · `Configuration`_ · `Entities`_ · `Automations`_ · `Develop`_

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Install
-------

1. In HACS, add ``https://github.com/belikh/ha-logan`` as a custom repository of type **Integration**.
2. Install **Logan City Council** and restart Home Assistant.
3. Open **Settings > Devices & Services > Add integration** and select **Logan City Council**.

|

Configuration
-------------

Setup uses a two-step flow with native **Configure** (options) and **Reconfigure** support.

.. list-table::
   :header-rows: 1

   * - Step
     - Fields
   * - |pin-l| |pin-d| Location
     - Home Assistant zone (default ``zone.home``), local search radius (1 to 50 km, default 5 km), bushfire warning radius (5 to 100 km, default 25 km), and an optional waste address (leave blank to auto-detect from zone coordinates).
   * - |check-l| |check-d| Confirm
     - Review the matched Council address, bin day, recycling week, and green waste subscription. Enter a different address or clear the field to continue without a bin schedule.

You can adjust the zone, radii, waste address, or polling intervals at any time. Defaults poll emergency and river feeds every 10 minutes (5 to 60 min), weather every 30 minutes (15 to 180 min), Seqwater dams every 6 hours, and community and waste feeds every 6 hours (1 to 48 h).

|

Entities
--------

Home Assistant groups entities under seven service devices:

.. list-table::
   :header-rows: 1

   * - Device
     - Platforms
     - Data included
   * - |calendar-l| |calendar-d| Logan Waste
     - sensor, binary_sensor, calendar
     - Next general waste, recycling, and optional green waste dates, canonical bin day, this week's bins, put-out-tonight binary sensors, and the ``Waste collection`` calendar (``Logan_City_Bin_Collection``).
   * - |alert-l| |alert-d| Logan Emergency
     - sensor, binary_sensor, geo_location
     - Live QFD bushfire warnings with dynamic map pins, nearest Basin 145 WMIP river water-level gauge, and nearest Logan emergency service facility (``EmergencyServicesLCC``).
   * - |refresh-l| |refresh-d| Logan Weather & Water
     - sensor
     - Nearest Bureau of Meteorology AWS observation (Greenbank, Archerfield, Beaudesert, Redland, or Gold Coast Seaway) for temperature, rain since 9 am, humidity, wind, gust, and pressure, plus Seqwater dam levels (Wyaralong, Hinze, Leslie Harrison, Wivenhoe, and Somerset).
   * - |file-l| |file-d| Logan Planning
     - sensor
     - Nearby undecided development applications, active operational works sites, and current-year counts for decided DAs, building works, and plumbing applications.
   * - |pin-l| |pin-d| Logan Community
     - sensor
     - Nearest Logan library branch (address, phone, services, access, and opening hours) and nearest active park (excluding cemeteries).
   * - |home-l| |home-d| Logan Property Profile
     - sensor
     - Council division, suburb, plan area, LPS2015 planning zone (with TLPI 1/2026), precinct, and overlay attributes for flood, bushfire, landslide, waterway, wetland, erosion, acid sulphate soils, and biodiversity.
   * - |bell-l| |bell-d| Logan Holidays
     - binary_sensor, calendar
     - ``QLD public holiday`` (Nager.Date ``AU-QLD`` across the current and next year), ``QLD school holidays`` (Education ICS filtered to school holiday periods), and a combined ``QLD holidays`` calendar.

.. raw:: html

   <table>
     <tr align="left"><th>Note</th></tr>
     <tr><td>

General waste runs weekly. Recycling alternates fortnightly on ``Week 1`` or ``Week 2`` anchored to Monday 2026-01-05. Green waste is opt-in in Logan, so ``Next green waste collection`` stays unavailable unless ``Green_Waste_Week`` is set on your property record. Public-holiday collection shifts are not modelled.

.. raw:: html

   </td></tr>
   </table>

|

Unavailable upstream feeds
--------------------------

Earlier versions queried ``Logan_City_Council_Road_Blocks``, which is a static 2017 street-segment layer rather than live road closures, so this version removes it. Logan's ``Flood_Cameras`` image URLs return HTTP 403, ``Water_Disruptions_My_Logan_Web_View`` mostly contains stale 2023 to 2024 records and test rows, and ``Logan_City_Council_Safety_Van_Deployment_Locations`` dates from 2016, so none of those datasets are polled. QLDTraffic API v2 requires an API key (HTTP 401 without one) and is omitted.

|

Automations
-----------

.. code-block:: yaml

   alias: "Logan - Bin Night Reminder"
   trigger:
     - trigger: time
       at: "18:00:00"
   condition:
     - condition: state
       entity_id: binary_sensor.logan_waste_put_bins_out_tonight
       state: "on"
   action:
     - action: notify.mobile_app_phone
       data:
         title: "Put the bins out tonight"
         message: "Collection tomorrow: {{ states('sensor.logan_waste_this_week_s_bins') }}"

.. code-block:: yaml

   alias: "Logan - Bushfire Alert"
   trigger:
     - trigger: state
       entity_id: binary_sensor.logan_emergency_bushfire_warning_nearby
       to: "on"
   action:
     - action: notify.mobile_app_phone
       data:
         title: "Logan bushfire warning"
         message: "{{ state_attr('sensor.logan_emergency_bushfire_warnings', 'highest_level') }} warning within your configured radius."

|

Develop
-------

.. code-block:: sh

   uv sync
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy custom_components tests
   uv run pytest

The ``ci``, ``hacs``, and ``hassfest`` workflows in ``.github/workflows/`` run linting, formatting, typing, pytest, HACS validation, and hassfest on push and pull requests.

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Licence
-------

MIT. Unofficial; not endorsed by Logan City Council or the Queensland Government.
Data: Logan City Council Open Data (CC BY 4.0), Queensland Fire Department (QFD), Queensland Water Monitoring Information Portal (WMIP), Bureau of Meteorology (BoM), Seqwater, Queensland Department of Education, and Nager.Date.

|

.. raw:: html

   <p align="right"><sub>jupiter.au</sub></p>

.. |pin-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |pin-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |home-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/home-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |home-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/home-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |check-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/check-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |check-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/check-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |calendar-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |calendar-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-dark.svg#gh-dark-mode-only
   :width: 20
.. |refresh-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |refresh-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |bell-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |bell-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |file-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |file-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |alert-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |alert-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
