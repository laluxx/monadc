#!/usr/bin/env bash
# package-release.sh BUILD OUTPUT: install BUILD into a relocatable archive.
set -euo pipefail
build=$1 output=$2
version=$(sed -n 's/^#define MONAD_VERSION "\(.*\)"$/\1/p' src/version.h)
name=monad-$version-linux-x86_64
if [[ ${GITHUB_REF:-} == refs/tags/* && $GITHUB_REF != "refs/tags/v$version" ]]; then
  echo "tag ${GITHUB_REF#refs/tags/} does not match src/version.h ($version)" >&2
  exit 1
fi
mkdir -p "$output"
cmake --install "$build" --prefix "$output/$name" --strip
cp README.md CHANGELOG.md "$output/$name/"
tar -C "$output" -czf "$output/$name.tar.gz" "$name"
(cd "$output" && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256")
