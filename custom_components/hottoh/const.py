"""Constants for the HottoH integration."""

from homeassistant.const import Platform

DOMAIN = "hottoh"
PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

HOTTOH_DEFAULT_HOST = "192.168.4.10"
HOTTOH_DEFAULT_PORT = 5001

CONF_AWAY_TEMP = "away_temp"
CONF_ECO_TEMP = "eco_temp"
CONF_COMFORT_TEMP = "comfort_temp"

DEFAULT_AWAY_TEMP = 15.0
DEFAULT_COMFORT_TEMP = 20.0
DEFAULT_ECO_TEMP = 18.0

# Seconds to wait for the first data frame after opening the connection.
CONNECT_TIMEOUT = 20
# Seconds to wait for the connection to be released (single-client module).
DISCONNECT_TIMEOUT = 5

DEFAULT_FAN_MAX = 6

# Seconds a requested value is shown while the stove has not reported it.
OPTIMISTIC_TIMEOUT = 20

# State codes used for alarms. The action sensor shows those hottohpy does not
# name as "alarm", with the code in the raw_state attribute.
ALARM_CODES = range(50, 100)
