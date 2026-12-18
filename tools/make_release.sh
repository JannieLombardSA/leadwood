#!/bin/sh
# Builds dist/gpu-dashboard-<version>.tar.gz and dist/SHA256SUMS from the
# committed code. The GitHub workflow runs this automatically; you can also
# run it by hand to test.
set -e
cd "$(dirname "$0")/.."
VERSION=$(python3 -c 'import re; print(re.search(r"__version__ = \"(.+?)\"", open("gpu_dashboard/__init__.py").read()).group(1))')
rm -rf dist && mkdir dist
git archive --format=tar.gz --prefix="gpu-dashboard-$VERSION/" -o "dist/gpu-dashboard-$VERSION.tar.gz" HEAD
(cd dist && sha256sum "gpu-dashboard-$VERSION.tar.gz" > SHA256SUMS)
echo "Built version $VERSION in dist/"
