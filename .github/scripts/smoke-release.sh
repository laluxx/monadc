#!/usr/bin/env bash
# smoke-release.sh ARCHIVE: use an unpacked release the way its reader would.
set -euo pipefail
work=$(mktemp -d)
tar -C "$work" -xzf "$1"
monad=$(echo "$work"/monad-*/bin/monad)
cd "$work"

"$monad" --version
test "$("$monad" -e '3 + 3' | tail -1)" = 6

printf 'show "Hello from Monad"\n' > hello.mon
"$monad" hello.mon -o hello
test "$(./hello)" = "Hello from Monad"

cat > colour.mon <<'MONAD'
module Colour where
data Colour :: Set
  Red : Colour
  Green : Colour
answer : Colour -> Signed64
answer Red = 1
answer Green = 42
main : Signed64
main = answer(Green)
MONAD
"$monad" --backend=x86-64 colour.mon -o colour
status=0; ./colour || status=$?
test "$status" = 42

# The backend itself must need no host tools once it is built.
rm colour
env PATH= "$monad" --backend=x86-64 colour.mon -o colour
status=0; ./colour || status=$?
test "$status" = 42
echo "release smoke test passed"
