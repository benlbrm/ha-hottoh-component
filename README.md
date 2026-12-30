[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]][license]

[![hacs][hacsbadge]][hacs]
[![Project Maintenance][maintenance-shield]][user_profile]

[![Discord][discord-shield]][discord]
[![Community Forum][forum-shield]][forum]


**This component will set up the following platforms.**

Platform | Description
-- | --
`climate` | Thermostat: on / off, target temperature, presets (away, eco, comfort), fan 1 speed.
`number` | Power level setting.
`select` | Fan 1 / 2 / 3 speed settings: 0 .. max, plus auto for fan 1 (as many fans as the stove has).
`switch` | Stove on / off, eco mode, chrono mode.
`sensor` | Action, smoke temperature, smoke fan speed, power level.
`sensor` | Room temperature 1 / 2 / 3 and water temperature, if available on the stove.
`sensor` | Fan 1 / 2 / 3 speed and air exchanger, as many as the stove has. The fan speed is the level (not a percentage); fan 1 reads `auto` in automatic mode.
`sensor` | Wifi signal (diagnostic, disabled by default).
`binary_sensor` | Alarm, with the code of the stove in the `code` attribute.
`binary_sensor` | Water pump, if available on the stove.

Values are pushed to Home Assistant as soon as the stove reports them
(about every second), and commands are sent immediately.

> **One connection only.** The wifi module of the stove accepts a single
> TCP connection on port 5001. If the integration cannot connect, close the
> mobile app or any other client (Jeedom, script...) and try again.

### Dashboard card

[Pellet Flame Card](https://github.com/paskyecijano/pellet-flame-card) is a
dashboard card for the stove. It finds the entities of this integration by
itself.

### Services

The `hottoh.*` services (`set_temperature`, `set_power_level`,
`set_speed_fan_1/2/3`, `turn_on`, `turn_off`, `eco_mode_turn_on/off`,
`chrono_mode_turn_on/off`) are kept for existing automations and act on every
configured stove. For new automations, prefer the standard `climate`,
`number`, `select` and `switch` actions on the entities.

### Change in 2026.12.8: fan speed sensors are levels

The fan 1 / 2 / 3 speed sensors no longer have the `%` unit: the value is the
speed level of the fan, and fan 1 reads `auto` when the stove manages its
speed. Home Assistant may raise a repair about the long term statistics
recorded with the old unit; fan 1 no longer records statistics.

### Breaking change in 2026.12.7: fan settings are select entities

The fan 1 / 2 / 3 speed settings were `number` entities; they are now
`select` entities, so that fan 1 can be set to `auto` (the stove manages the
fan speed by itself). The old `number` entities are removed when the
integration starts:

- the entity ids change from `number.<stove>_fan_N_setting` to
  `select.<stove>_fan_N_setting`: update your automations, scripts and
  dashboards, replacing `number.set_value` with `select.select_option`;
- the state is now a text (`"0"` .. `"6"`, or `"auto"` for fan 1): in
  templates, compare with `states(...) | int` or with `"auto"`;
- a name, icon, area or disabled state customized on the old entity is not
  carried over, and its history stays under the old entity id.

The `hottoh.set_speed_fan_1/2/3` services and the fan mode of the `climate`
entity are unchanged.

{% if not installed %}
## Installation

1. Add this repository to HACS.
2. Click install.
3. In the HA UI go to "Configuration" -> "Integrations" click "+" and search for "Hottoh".

{% endif %}


## Configuration is done in the UI

Host and port of the wifi module, and the temperatures of the presets. They
can be changed later with **Configure** on the integration.

## Development

```shell
pip install -r requirements_test.txt
pytest
scripts/lint
```

<!---->

***

[integration_hottoh]: https://github.com/benlbrm/ha-hottoh-component
[buymecoffee]: https://www.buymeacoffee.com/benlbrm
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=for-the-badge
[commits-shield]: https://img.shields.io/github/commit-activity/y/benlbrm/ha-hottoh-component.svg?style=for-the-badge
[commits]: https://github.com/benlbrm/ha-hottoh-component/commits/master
[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[discord]: https://discord.gg/Qa5fW2R
[discord-shield]: https://img.shields.io/discord/330944238910963714.svg?style=for-the-badge
[exampleimg]: example.png
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg?style=for-the-badge
[forum]: https://community.home-assistant.io/
[license]: https://github.com/benlbrm/ha-hottoh-component/blob/main/LICENSE
[license-shield]: https://img.shields.io/github/license/benlbrm/ha-hottoh-component.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-benlbrm-blue.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/benlbrm/ha-hottoh-component.svg?style=for-the-badge
[releases]: https://github.com/benlbrm/ha-hottoh-component/releases
[user_profile]: https://github.com/benlbrm
