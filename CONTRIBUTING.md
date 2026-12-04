# Contributing

## Adding support for your gateway

1. Open a **Hardware compatibility report** issue with model, EXOS version and ISP.
2. If you can, capture responses from your own gateway (read-only calls listed in
   [docs/research/local-api.md](docs/research/local-api.md)), save each body as
   `<name>.raw`, and run:

   ```
   python scripts/sanitize_fixtures.py <raw_dir> tests/fixtures/<model>_exos_<version>
   ```

   The script replaces MACs, IPs, names, SSIDs and serials and refuses to write output
   that still contains an input value. **Review every file by hand before submitting.**
   Never submit passwords, cookies, raw captures or screenshots with personal data.

## Rules

- Read-only by default. Any state-changing feature needs an issue and design first.
- Do not add code copied from GPL or unlicensed projects, Calix firmware, or Calix web bundles.
  Protocol facts may be documented in your own words.
- Tests must run without a gateway. Live tests are opt-in and local only.

## Development

See [docs/development/testing.md](docs/development/testing.md).
