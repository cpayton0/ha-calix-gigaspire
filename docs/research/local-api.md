# EXOS local web API (customer admin interface)

Calix does not publish this API. Everything here comes from observing the gateway's
own web interface and testing read-only calls against one gateway. It may be wrong
or incomplete for other models and firmware. Values in examples are synthetic.

Observed on: **GS5229XG (GigaSpire BLAST u6txg), EXOS 26.1.0, T-Mobile Fiber, 2026-12-04.**
Independent corroboration for EXOS 25.4 (GS4227/GS4227W) comes from the protocol notes of
[workshop144/ansible-collection-calix-exos](https://github.com/workshop144/ansible-collection-calix-exos/blob/main/docs/api-notes.md)
(GPL-3.0; facts only, no code reused).

## Transport

| Item | Observation |
|---|---|
| Server | `micro_httpd`, HTTPS on 443. HTTP on 80 also answers (EXOS 25.4 redirects to 443). |
| Certificate | Self-signed, subject = issuer = `O=Calix Inc, OU=Premises`, 20-year validity. Pin by SHA-256 fingerprint. |
| Frontend | AngularJS 1.x "BlurAdmin" single-page app with hash routes (`/#/html/...`) plus a micro-frontend (`/#/sub/...`). Bundles under `/scripts/authen-common-*.js` are served gzip-encoded. Static CSS is served without login; everything else returns the login page until authenticated. |
| Requests | Every call is `POST /<name>.cmd` (or `.cgi`), form-urlencoded or JSON, usually with an `action` field. The UI's `wrapData` factory maps pages to `{cmd, action}` pairs. |
| Replies | JSON. Numbers are often strings (`"1"`, `"8.43%"`). Empty objects may contain a space (`{ }`). |
| Errors | HTTP 200 with a plain-text body `#ERROR_nnn`. `019` = not supported on this model/firmware. `078` seen for `analytics_status`, `upgrade_history`. An empty body is normal for writes and for reads with nothing to list. |
| No session | HTTP 200 with the HTML login page for any path. |

## Authentication and session

1. `POST /login_nonce.cmd`, empty body: returns a 64-character hex nonce as plain text.
2. `POST /login.cgi`, form `Username`, `auth`, `nonce` where
   `auth = hex(sha256("<username>:<nonce>:<password>"))`.
   - Success: HTTP 200, empty body, cookies `Authorization` and `csrf_token`.
   - Failure: non-200 with JSON `{status, count, total_count, locktime}`.
     `status` 1 = wrong credentials (`count` of `total_count` failures before lockout),
     101 = remote login disabled, 102 = account disabled, other = locked for `locktime` minutes.
3. **EXOS 26.1:** every later request must send header `X-CSRF-Token` = the second
   `.`-separated segment of the `csrf_token` cookie. Without it, `logout.cgi` returns
   `403 Invalid CSRF token`. EXOS 25.4 did not use this header.
4. `POST /logout.cgi` ends the session. EXOS 25.4 notes say the gateway then resets the connection.
5. A second login (for example from Home Assistant) does not end an existing browser session (EXOS 25.4 notes).
6. `get_access_status.cmd` (lockout counters without a session, EXOS 25.4): on EXOS 26.1 the
   gateway reset the connection. **Unverified** on 26.1; not used.

The client logs in once, reuses the session, re-logs in once when it sees the login
page, and never retries a rejected login.

## Read endpoints

Status: **V** = verified read on the GS5229XG/EXOS 26.1, **D** = present in the UI bundle, untested,
**X** = returns an error on this firmware.

| Endpoint | Body | Status | Data | UI page |
|---|---|---|---|---|
| `status_system.cmd` | JSON `{}` (25.4: form `action=get`) | V | `system_info` rows: local time, Model Number, FSAN, Serial Number, Host Name, Device Uptime (`22D 6H 3M 27S`), EXOS Version, Operational Mode (`RG`), Operational Role (`Controller`); `cpu_info` (avg + per core `CPU Used`), `mem_info` (KB), `space_info` (KB) | Status → System |
| `status_connection.cmd` | `action=getStatus` | V | `connection.{wan,ipv4,ipv6}.state` (2 = up, 3 = not configured) and `color`; `gateway` rows: WAN MAC, upstream/downstream rate (`2200 Mbps`), WAN IPv4, DNS, ISP protocol, radio summary | Status → Connection |
| `internet_status.cmd` | `action=getStatus` | V | IPv4/IPv6 status, WAN protocol, MTU/MSS, TCP connection count, RWIN, **WAN packets sent/received**, IPv4 addressing, **Link Uptime**; `ipv6_addressing`, `_6rd`, `ds_lite`, `mapt` lists | Status → Internet |
| `device_table.cmd` | `action=get` | V | `ipv4` / `ipv6` client lists: `macAddress`, `ipAddress`, `deviceName`, `interfaceType` (`802.11`/`Ethernet`), `isActive`, `type`, `dhcpPool`, `configure.name`; `active_count` | Status → Devices |
| `test_emesh.cmd` | `action=read_light` / `read_full` | V | Mesh topology tree: controller, backhaul (`wifi`/`ethernet`, band, channel), satellites (Name, MAC, IP, Model Number, EXOS Version, Backhaul Up/Down Rate, Backhaul RSSI, Backhaul Efficiency), hosts (with `read_full`: per-client local RSSI, US/DS rate, end-to-end efficiency and rating); `client_statistics` quality buckets. `read_full` is about 28 KB for 43 clients. Satellites also report clients wired to their own Ethernet ports. | Home (dashboard) |
| `wlinfo.cmd` | `action=get_status` | V | Per-SSID radio state, mode (`11ax`), band, channel, security type, packet counters. Contains SSIDs. | Status → Wi-Fi |
| `wlinfo.cmd` | `action=get_radio_setup` | V | Per-band capability flags (5G, 2.4G, 6G; DFS, MIMO, 160 MHz) | Wireless → Radio |
| `status_lanstatus_ipv6.cmd` | form `{}` | V | Ethernet ports: `port_id`, `rate` (`1000M` or `Disconnected`), IPv4/IPv6 packet counters | Status → Ethernet |
| `board_capabilities.cmd` | form `{}` | V | Port counts, radio bands, `wifi7 support`, `poe support`, `gw support` | (capability detection) |
| `cgi_parameter_value.cmd` | `action=get`, `ejGetOtherVal=<names>` or `ejGetVal=<names>` | V | Named-parameter getter. Known names: `sysInfo.DeviceType` (`controller`/`satellite`), `sysInfo.modelNumber`, `sysInfo.wan_type` (`gpon`), `sysInfo.mode` (`res`), `sysInfo.mgmtprotocol` (`OMCI`), `hsiIps`. Unknown names are omitted. | (app bootstrap) |
| `quickstart.cmd` | `action=get_wan_status` | V | `{status: "detected", touchless}` | Quick Start |
| `emesh_status.cmd` | `action=read_full` | X `#ERROR_019` | (alternate mesh endpoint referenced by the Devices page) | Status → Devices |
| `wlinfo.cmd` | `action=get_radio_status` | X (empty) | | Wi-Fi analyzer |
| `analytics_status.cmd`, `upgrade_history.cmd` | | X `#ERROR_078` | | |
| `visual_home_hidra.cmd` | `hidra_type=client/home_happiness/...`, time range | D | Historical client link status, Wi-Fi "happiness", channel stats | Beta → Wi-Fi Analytics |
| `apps.cmd`, `application.cmd` (`list`), `status_gps.cmd`, `lldp.cmd` (`getstatus`), `qos.cmd` (`readall`), `tr369.cmd` (`read_all`), `getmcstats.cmd`, `firewallLog.cmd`, `webactivitylog.cmd`, `utilities_systemlog.cgi` | various | D | | various |

CPU note (timing test on EXOS 26.1, 2026-12-04): `cpu_info` is computed over the interval since
the previous status call. Calls 1-15 s apart return live values; two calls 0.1 s apart return
noise (for example 37%). At irregular moments, including the first call of a session and some
calls after 20-90 s gaps, the gateway instead returns a fixed snapshot (`avg` 8.43% with the
same per-core values) that did not change for 10 hours. It is not a usable average. The client
therefore reads twice, 2 s apart, and reports the second reading.
Memory is in KB; the UI computes used
memory as Used - Shared - Buffers - Cached.

## State-changing endpoints (not used, not called)

The bundle contains write paths for reboot (`rebootinfo.cgi`), restore/factory reset,
firmware upgrade (`saupdate*.cmd`), Wi-Fi (`wlinfo.cmd` set actions, `wireless_*.wl`, `wps.cmd`),
DHCP, port forwarding, DMZ, firewall, parental controls (`detail_access.cmd`,
`serviceBlocking*`, `websiteBlocking*`), device rename (`device_table.cmd action=set`),
ping/traceroute (`ping_test.cmd`, `traceroute.cmd`), LED, STP, TR-069 settings and
WAN/VLAN provisioning (`service_wan_vlan_setting.cmd`). Writes that carry secrets use an
extra nonce from `get_nonce.cmd` (EXOS 25.4 notes describe an XOR scheme). None of these
were invoked. Controls need separate design, safeguards and owner approval before live tests.

## Other local services on the gateway

| Service | Observation |
|---|---|
| UPnP IGD | MiniUPnPd on TCP 5000 (`/rootDesc.xml`): friendlyName and manufacturer `EXOS router`, `WANCommonInterfaceConfig` and `WANIPConnection`. Home Assistant's core `upnp` integration can read WAN byte counters and status from it. No reply to an SSDP M-SEARCH from the test host. |
| DNS | TCP 53. |
| SNMP, TR-064, SSH, telnet | Not found / not tested. No credential guessing was done. |

## Optical (PON) diagnostics

No optical code exists in the customer UI bundle on EXOS 26.1 (no Rx/Tx power, transceiver,
or PON state), and `cgi_parameter_value.cmd` returns nothing for plausible names. Public Calix
documentation shows optical readings only in operator systems (OLT/CMS/Operations Cloud, OMCI).
Status: **Unsupported locally / Restricted to the ISP.** See [feature-matrix.md](feature-matrix.md).
