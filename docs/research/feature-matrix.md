# Feature matrix

Hardware under test: GS5229XG, EXOS 26.1.0 (T-Mobile Fiber), with one GM1028 satellite.
Statuses: **Verified — Local**, **Verified — Cloud**, **Discovered — Untested**,
**Theoretically Possible**, **Restricted**, **Unsupported**, **Unknown**.
"Integration" says what version 0.1.0 exposes.

## Gateway and system

| Feature | Status | Source | Integration |
|---|---|---|---|
| Online/reachable | Verified — Local | any call | entity availability |
| Uptime | Verified — Local | `status_system.cmd` Device Uptime | `Last boot` timestamp |
| Model, serial, FSAN | Verified — Local | `status_system.cmd` | device registry |
| Firmware version | Verified — Local | `status_system.cmd` EXOS Version | device `sw_version` |
| Hardware revision | Unknown | not seen | — |
| Firmware update availability | Restricted | ISP-managed (TR-069/Calix cloud); `upgrade_history` returns `#ERROR_078` | — |
| CPU utilization | Verified — Local | `status_system.cmd` cpu_info | `CPU usage` |
| Memory utilization | Verified — Local | `status_system.cmd` mem_info | `Memory usage` |
| Storage | Verified — Local | `status_system.cmd` space_info | `Storage available` (disabled) |
| Temperature | Unsupported | not in customer UI | — |
| System logs | Discovered — Untested | `utilities_systemlog.cgi` | — |
| Restart history | Unknown | — | — |

## Internet and WAN

| Feature | Status | Source | Integration |
|---|---|---|---|
| WAN connection status | Verified — Local | `status_connection.cmd` | `WAN` binary sensor |
| IPv4/IPv6 status | Verified — Local | `status_connection.cmd`, `internet_status.cmd` | `IPv4`, `IPv6` (disabled) |
| Public IPv4 | Verified — Local | `status_connection.cmd` | `WAN IPv4 address` |
| IPv6 address/prefix | Discovered — Untested | `internet_status.cmd ipv6_addressing` (empty on this ISP) | — |
| Connection uptime | Verified — Local | `internet_status.cmd` Link Uptime | `WAN connected since` |
| Negotiated WAN rate | Verified — Local | `status_connection.cmd` up/down rate | link-rate sensors |
| Provisioned speed | Unknown | — | — |
| Packet counters | Verified — Local | `internet_status.cmd` | packet sensors (disabled) |
| Byte counters / throughput | Verified — Local (UPnP) | MiniUPnPd `WANCommonInterfaceConfig` | use HA core `upnp` |
| WAN errors/drops | Unknown | — | — |
| DNS configuration | Verified — Local | `status_connection.cmd` | diagnostics only |
| TCP connection count | Verified — Local | `internet_status.cmd` | `TCP connections` (disabled) |
| Router-native speed test | Discovered — Untested | app feature; no local endpoint found | — |

## Fiber ONT (high priority for the owner)

| Feature | Status | Source |
|---|---|---|
| Optical Rx/Tx power, transceiver temperature/voltage/bias | **Unsupported locally / Restricted** | no code in customer UI; operator-only per Calix docs (OLT, OMCI, Operations Cloud) |
| PON registration / link state | Restricted (indirect: WAN state) | `sysInfo.wan_type=gpon`, `mgmtprotocol=OMCI` only |
| LOS, FEC, error counters, alarms, history | Restricted | operator systems |
| ONT uptime | Verified — Local (indirect) | gateway uptime + WAN link uptime |

Correlating outages: use the `WAN` binary sensor and `WAN connected since` with HA's
history. Optical cause analysis needs the ISP.

## LAN and clients

| Feature | Status | Source | Integration |
|---|---|---|---|
| Client inventory, hostname, IP, MAC | Verified — Local | `device_table.cmd` | trackers (opt-in) |
| Online/offline | Verified — Local | `isActive` | tracker state |
| Wired vs wireless | Verified — Local | `interfaceType` | tracker attribute |
| Access point per client | Verified — Local | `test_emesh.cmd read_full` | tracker attribute |
| Client RSSI, link rates, efficiency | Verified — Local | `test_emesh.cmd read_full` | RSSI attribute |
| Per-client throughput/usage | Discovered — Untested | `visual_home_hidra.cmd` (history) | — |
| DHCP reservations | Discovered — Untested | `dhcp_reservation.cmd action=init` (EXOS 25.4 notes) | — |
| Ethernet port link speed | Verified — Local | `status_lanstatus_ipv6.cmd` | per-port speed sensors |
| Connected client count | Verified — Local | `device_table.cmd` | `Connected clients` |
| Client quality buckets | Verified — Local | `test_emesh.cmd client_statistics` | `Clients with poor link` |

## Wi-Fi and mesh

| Feature | Status | Source | Integration |
|---|---|---|---|
| SSIDs, radio state, band, channel, mode | Verified — Local | `wlinfo.cmd get_status` | diagnostics |
| Radio capabilities | Verified — Local | `wlinfo.cmd get_radio_setup`, `board_capabilities.cmd` | — |
| Channel utilization | Discovered — Untested | `visual_home_hidra.cmd channel` | — |
| Satellite discovery, model, firmware | Verified — Local | `test_emesh.cmd` | satellite devices |
| Satellite online | Verified — Local | presence in topology | `Online` binary sensor |
| Backhaul type, band, RSSI, rates, efficiency | Verified — Local | `test_emesh.cmd` | satellite sensors |
| Clients per access point | Verified — Local | `test_emesh.cmd read_full` | `Connected clients` per satellite |
| Satellite uptime | Unknown | not in topology | — |
| Satellite own web UI | Theoretically Possible | bundle has a satellite UI mode; not probed | — |
| Roaming events | Discovered — Untested | `visual_home_hidra.cmd linkstatus` | — |

## Controls (not implemented; need owner approval to test)

| Feature | Status |
|---|---|
| Reboot gateway | Discovered — Untested (`rebootinfo.cgi`) |
| Reboot satellite | Unknown |
| Guest Wi-Fi on/off | Discovered — Untested (`wlinfo.cmd`/`wireless_multiplessid.wl`) |
| Pause client internet / schedules | Discovered — Untested (`detail_access.cmd`) |
| Radio on/off | Discovered — Untested |
| Speed test | Unknown (app only) |
| Rename client | Discovered — Untested (`device_table.cmd action=set`) |

## ISP account (T-Mobile Fiber)

Plan, billing, outages, notifications: **Unknown / no authorized customer API found.**
Billing moved to T-Life / T-Mobile.com. Out of scope for this integration.
