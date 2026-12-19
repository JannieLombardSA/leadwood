#!/bin/sh
# Builds dist/leadwood-<version>.tar.gz and dist/SHA256SUMS from the
# committed code. The GitHub workflow runs this automatically; you can also
# run it by hand to test.
#
# The app was called GPU Dashboard until 0.5.0. So that copies installed
# under that name can still update themselves, the archive also carries
# leadwood/resources/legacy/gpu_dashboard (with the app inside it) as a top-level
# gpu_dashboard folder, and the same archive is published a second time
# under the old file name, gpu-dashboard-<version>.tar.gz.
set -e
cd "$(dirname "$0")/.."
VERSION=$(python3 -c 'import re; print(re.search(r"__version__ = \"(.+?)\"", open("leadwood/__init__.py").read()).group(1))')
TOP="leadwood-$VERSION"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

rm -rf dist && mkdir dist
git archive --format=tar --prefix="$TOP/" HEAD | tar -x -C "$WORK"
cp -r "$WORK/$TOP/leadwood/resources/legacy/gpu_dashboard" "$WORK/$TOP/gpu_dashboard"
cp -r "$WORK/$TOP/leadwood" "$WORK/$TOP/gpu_dashboard/leadwood"
tar -czf "dist/$TOP.tar.gz" -C "$WORK" "$TOP"
cp "dist/$TOP.tar.gz" "dist/gpu-dashboard-$VERSION.tar.gz"
(cd dist && sha256sum "$TOP.tar.gz" "gpu-dashboard-$VERSION.tar.gz" > SHA256SUMS)
echo "Built version $VERSION in dist/"
