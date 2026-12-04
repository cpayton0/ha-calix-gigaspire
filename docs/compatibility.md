# Hardware compatibility

| Model | Firmware | ISP | Status | Notes |
|---|---|---|---|---|
| GigaSpire BLAST u6txg **GS5229XG** | EXOS 26.1.0 | T-Mobile Fiber | **Tested and supported** | Integrated XGS-PON ONT; controller role |
| GigaSpire u4m **GM1028** (satellite) | EXOS 26.1.0 | T-Mobile Fiber | **Tested (via gateway)** | Reported through the gateway's mesh topology |
| GS4227, GS4227W | EXOS 25.4.0 | various | Expected compatible but unverified | Same login and endpoints per workshop144 notes; no CSRF header on 25.4 (the client handles both) |
| GS4139E | EXOS (version unknown) | various | Expected compatible but unverified | CSRF session variant per LoomNode/calix-pf |
| Other GigaSpire BLAST (u4, u6, u10…) | EXOS | various | Unknown | Please file a hardware compatibility report |
| GigaCenter / C844G | pre-EXOS | various | Unsupported | Different login and paths |

Do not assume a model works because it is in the same family. Reports with sanitized
fixtures (`scripts/sanitize_fixtures.py`) are the fastest way to add support.
