"""Constants for the Logan City Council integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "logan"
MANUFACTURER = "Logan City Council"
MODEL = "Logan Open Data"
LOCAL_TIMEZONE = "Australia/Brisbane"

# Config & options keys
CONF_ZONE = "zone"
CONF_ADDRESS = "address"
CONF_RADIUS_KM = "radius_km"
CONF_BUSHFIRE_RADIUS_KM = "bushfire_radius_km"
CONF_EMERGENCY_INTERVAL_MIN = "emergency_interval_min"
CONF_ENVIRONMENT_INTERVAL_MIN = "environment_interval_min"
CONF_COMMUNITY_INTERVAL_HOURS = "community_interval_hours"
CONF_SCAN_INTERVAL = "scan_interval_hours"

# Defaults
DEFAULT_ZONE = "zone.home"
DEFAULT_RADIUS_KM = 5.0
DEFAULT_BUSHFIRE_RADIUS_KM = 25.0
DEFAULT_EMERGENCY_INTERVAL = timedelta(minutes=10)
DEFAULT_ENVIRONMENT_INTERVAL = timedelta(minutes=30)
DEFAULT_COMMUNITY_INTERVAL = timedelta(hours=6)
DEFAULT_DAM_REFRESH_INTERVAL = timedelta(hours=6)
DEFAULT_SCAN_INTERVAL = DEFAULT_COMMUNITY_INTERVAL

MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 48
MIN_EMERGENCY_INTERVAL_MIN = 5
MAX_EMERGENCY_INTERVAL_MIN = 60
MIN_ENVIRONMENT_INTERVAL_MIN = 15
MAX_ENVIRONMENT_INTERVAL_MIN = 180

# HTTP client tuning
HTTP_TIMEOUT_SECONDS = 15
WMIP_TIMEOUT_SECONDS = 30
HTTP_MAX_RETRIES = 2
HTTP_RETRY_BACKOFF_SECONDS = 0.75
MAX_CONCURRENT_REQUESTS = 6

# Device group keys
DEVICE_WASTE = "waste"
DEVICE_EMERGENCY = "emergency"
DEVICE_ENVIRONMENT = "environment"
DEVICE_PLANNING = "planning"
DEVICE_COMMUNITY = "community"
DEVICE_PROPERTY = "property"
DEVICE_HOLIDAYS = "holidays"

# Logan City Council ArcGIS Open Data (org ZUCWDRj8F77Xo351)
ARCGIS_ORG_ID = "ZUCWDRj8F77Xo351"
ARCGIS_BASE_URL = f"https://services5.arcgis.com/{ARCGIS_ORG_ID}/arcgis/rest/services"

# Waste collection (updated nightly; point geometry supports spatial lookup)
URL_WASTE = f"{ARCGIS_BASE_URL}/Logan_City_Bin_Collection/FeatureServer/0/query"

# Planning & development applications (updated nightly / actively maintained)
URL_UNDECIDED_DA = (
    f"{ARCGIS_BASE_URL}/"
    "Logan_City_Undecided_Development_Applications/FeatureServer/0/query"
)
URL_DECIDED_DA = (
    f"{ARCGIS_BASE_URL}/"
    "Logan_City_Decided_Development_Applications/FeatureServer/0/query"
)
URL_BUILDING_WORKS = (
    f"{ARCGIS_BASE_URL}/"
    "Logan_City_Council_Building_Works_Applications/FeatureServer/0/query"
)
URL_PLUMBING_APPS = (
    f"{ARCGIS_BASE_URL}/Logan_City_Council_Plumbing_Applications/FeatureServer/0/query"
)
URL_OPERATIONAL_WORKS = f"{ARCGIS_BASE_URL}/Operational_Works_DWH/FeatureServer/0/query"

# Property profile & LPS2015 planning scheme overlays (with TLPI 1/2026)
URL_PROPERTY_REPORT = (
    f"{ARCGIS_BASE_URL}/"
    "Property_Report_(LPS2015_with_TLPI_1_2026)/FeatureServer/0/query"
)
URL_SUBURBS = f"{ARCGIS_BASE_URL}/VIEW_Logan_Suburbs/FeatureServer/0/query"

# Community & emergency service facilities
URL_LIBRARIES = (
    f"{ARCGIS_BASE_URL}/Logan_City_Council_Library_Locations/FeatureServer/0/query"
)
URL_PARKS = f"{ARCGIS_BASE_URL}/LCC_Parks/FeatureServer/0/query"
URL_EMERGENCY_SERVICES = f"{ARCGIS_BASE_URL}/EmergencyServicesLCC/FeatureServer/0/query"

# Queensland Fire Department (QFD) live bushfire warnings GeoJSON
URL_QFD_BUSHFIRE = (
    "https://publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com/"
    "content/Feeds/BushfireCurrentIncidents/bushfireAlert.json"
)

# Queensland Water Monitoring Information Portal (WMIP) live stream telemetry
URL_WMIP_WEBSERVICE = (
    "https://water-monitoring.information.qld.gov.au/cgi/webservice.exe"
)
# Verified live Basin 145 (Logan-Albert Rivers) automatic telemetry gauges
WMIP_LOGAN_STATIONS: tuple[str, ...] = (
    "145014A",  # Logan River at Yarrahappini
    "145102B",  # Albert River at Bromfleet
    "145008A",  # Logan River at Round Mtn
    "145020A",  # Logan R at Rathdowney
    "145011A",  # Teviot Brook at Croftby
)
WMIP_VAR_WATER_LEVEL = "100.00"
WMIP_LOOKBACK_HOURS = 6

# Bureau of Meteorology (BoM) AWS observations around Logan
URL_BOM_OBS = "https://reg.bom.gov.au/fwo/IDQ60801/IDQ60801.{wmo_id}.json"
BOM_STATIONS: tuple[tuple[str, str, float, float], ...] = (
    ("94419", "Greenbank (Defence)", -27.7, 153.0),
    ("94575", "Archerfield", -27.6, 153.0),
    ("95575", "Beaudesert AWS", -28.0, 153.0),
    ("94561", "Redland (Alexandra Hills)", -27.5, 153.2),
    ("94580", "Gold Coast Seaway", -27.9, 153.4),
)

# Seqwater dam levels (Logan catchment & SEQ Grid supply dams)
URL_SEQWATER_DAMS = "https://www.seqwater.com.au/dam-levels"
SEQWATER_TARGET_DAMS: dict[str, str] = {
    "wyaralong": "Wyaralong",
    "hinze": "Hinze",
    "leslie_harrison": "Leslie Harrison",
    "wivenhoe": "Wivenhoe",
    "somerset": "Somerset",
}

# QLD public & school holidays
URL_NAGER_HOLIDAYS = "https://date.nager.at/api/v3/PublicHolidays/{year}/AU"
URL_QLD_SCHOOL_HOLIDAYS_ICS = (
    "https://education.qld.gov.au/about/Documents/qld-school-holidays.ics"
)
QLD_COUNTY_CODE = "AU-QLD"
