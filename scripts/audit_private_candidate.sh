#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
script_dir=$(cd "$(dirname "$0")" && pwd)
expected=$(docker image inspect simple-deploy-private:ci --format '{{.Id}}')
[[ "$expected" =~ ^sha256:[0-9a-f]{64}$ ]]
test "$(docker image inspect "$expected" --format '{{.Os}}/{{.Architecture}} {{.Config.User}}')" = 'linux/arm64 65534:65534'
flags=(--pull=never --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges:true --user=65534:65534 --memory=256m --memory-swap=256m --cpus=1 --pids-limit=64)
work=$(mktemp -d)
cd "$work"
timeout 120s docker run --rm "${flags[@]}" --entrypoint python "$expected" -B -c 'import unittest; r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover(".")); assert r.wasSuccessful() and not r.skipped and r.testsRun > 0'
timeout 30s docker run --rm "${flags[@]}" --entrypoint python "$expected" -B -c 'import importlib.metadata as m, json; print(json.dumps({d.metadata["Name"].lower():d.version for d in m.distributions()},sort_keys=True))' > actual-python.json
timeout 30s docker run --rm "${flags[@]}" --entrypoint cat "$expected" /lib/apk/db/installed > actual-apk.txt
status=0
output=$(timeout 15s docker run --rm "${flags[@]}" "$expected" 2>&1) || status=$?
test "$status" = 1
grep -Fq 'Runtime disabled' <<< "$output"
release=https://github.com/aquasecurity/trivy/releases/download/v0.77.0
archive=trivy_0.77.0_Linux-ARM64.tar.gz
checksums=trivy_0.77.0_checksums.txt
curl -fsSL --max-time 120 -o "$checksums" "$release/$checksums"
printf '%s  %s\n' '8bae635124385ea8e63dfbf5308ea30df8de6326a01be38368360b67de65977a' "$checksums" | sha256sum --check --strict
awk -v file="$archive" '$2 == file || $2 == "*"file {print}' "$checksums" > selected.sha256
test "$(wc -l < selected.sha256)" -eq 1
curl -fsSL --max-time 120 -o "$archive" "$release/$archive"
sha256sum --check --strict selected.sha256
tar -xzf "$archive" trivy
cid=$(docker create --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges:true --user=65534:65534 "$expected")
test "$(docker inspect "$cid" --format '{{.Image}}')" = "$expected"
docker export "$cid" > rootfs.tar
mkdir rootfs
tar --extract --file rootfs.tar --directory rootfs --no-same-owner --no-same-permissions
cmp rootfs/lib/apk/db/installed actual-apk.txt
./trivy rootfs --scanners vuln --list-all-pkgs --timeout 5m --format json --output rootfs-audit.json rootfs
./trivy image --image-src docker --platform linux/arm64 --scanners vuln --list-all-pkgs --timeout 5m --format json --output image-audit.json "$expected"
python3 "$script_dir/private_candidate.py" audit "$expected" actual-apk.txt actual-python.json rootfs-audit.json image-audit.json
printf '%s\n' "$expected" > "$RUNNER_TEMP/simple-deploy-private-config-id"
