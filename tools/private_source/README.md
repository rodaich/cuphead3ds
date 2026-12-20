# Private managed-input staging

The importer is a standalone Python 3.10+ utility for compatibility diagnostics
using files the operator is authorized to access. It does not execute files,
list private folders, publish input files, or download an archive.

Supply a private JSON manifest, version 1, containing entries with a relative
`path`, Drive file `id`, exact byte `size`, and preferably `sha256` (64 hex
digits). IDs must refer to files already accessible to the caller via Drive's
download endpoint. The importer does not authenticate to Google.

Example schema with placeholders (not real credentials or a valid input):

```json
{"version":1,"files":[{"path":"Data/Managed/Example.dll","id":"REPLACE_WITH_FILE_ID","size":12345}]}
```

Use `--manifest-file` for a private local document, or `--manifest-env` for an
injected CI variable. Managed selection downloads only named files and flattens
them into a private output directory. The destination must not already exist.

```sh
python tools/private_source/stage_drive.py --manifest-file /private/manifest.json \
  --output /private/staged --managed-prefix Data/Managed --name Example.dll
python -m unittest discover -s tools/private_source -v
```

The constructor compatibility workflow accepts the optional GitHub Actions
secret `CUPHEAD_INSTALLATION_MANIFEST`, with paths rooted at
`Cuphead_Data/Managed/`. The integrated suite needs the nine assembly names
listed in that workflow. If the manifest secret is absent, the existing archive
input mechanism is unchanged. Opening/renderer workflows have independent
inputs and are not configured by this option.

Never commit the actual manifest, downloaded files, or access links; keep them
in private temporary storage and remove after diagnostics. An exact size check
detects truncated transfers; SHA-256 additionally verifies identity when
provided. The importer checks the allowed HTTPS redirect domains, manifest
paths, duplicate names and transfer limits, and publishes the destination
only after all selected files pass validation.
