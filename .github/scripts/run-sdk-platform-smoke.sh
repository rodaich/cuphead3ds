#!/usr/bin/env bash
# Test-only port integration. This uses the exact SDK image already validated
# on Azahar in run 49890223056; no registry credentials or game files needed.
set -euo pipefail

image='docker.io/devkitpro/devkitarm@sha256:116afba8df8453961de2936ffab20dd441edf4d682856c1ec8b0e53d7ed0bbf5'
: "${GITHUB_WORKSPACE:?}" "${RUNNER_TEMP:?}" "${GITHUB_OUTPUT:?}"
repo="$(realpath -- "$GITHUB_WORKSPACE")"
umask 077
config="$(mktemp -d "$RUNNER_TEMP/sdk-docker.XXXXXX")"
trap 'rm -rf -- "$config"' EXIT
printf '{}\n' >"$config/config.json"

# Do not reuse an inherited Docker auth helper or a mutable :latest tag.
# Slow down between attempts, and fail here rather than running a stale image.
pulled=0
for delay in 0 6 18; do
    if ((delay)); then sleep "$delay"; fi
    if timeout 120s docker --config "$config" pull --platform linux/amd64 "$image"; then
        pulled=1
        break
    fi
done
if ((!pulled)); then
    echo "::error::Unable to pull the pinned public devkitARM SDK image"
    exit 1
fi

out="$(mktemp -d "$RUNNER_TEMP/cuphead-sdk-integration.XXXXXX")"
# The pinned image already ships Citro2D/Picasso and Python. The synthetic
# probe runs offline with only the source checkout and an empty output mount.
docker --config "$config" run --rm --pull=never --platform linux/amd64 \
    --network none --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" --env PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,source=$repo,target=/repo,readonly" \
    --mount "type=bind,source=$out,target=/out" \
    --workdir /repo "$image" bash -euo pipefail -c '
        python3 -m unittest tools.cuphead_builder.test_cuphead_original_startup_link
        python3 -m tools.cuphead_builder.platform_entry_sdk_test /out/result
    '
test -s "$out/result/sdk-platform-test.3dsx"
printf 'test_rom=%s\n' "$out/result/sdk-platform-test.3dsx" >>"$GITHUB_OUTPUT"
