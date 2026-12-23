#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

INSTALLED_ONLY=false
case "${1:-}" in
  "") ;;
  --installed) INSTALLED_ONLY=true; shift ;;
  *) echo "Usage: $0 [--installed]" >&2; exit 1 ;;
esac
if [ "$#" -ne 0 ]; then
  echo "Usage: $0 [--installed]" >&2
  exit 1
fi

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Required command '$1' was not found. See the iOS simulator E2E setup in README.md." >&2
    exit 1
  fi
}

require_command node

if ! node --version >/dev/null 2>&1; then
  echo "Node.js is installed but could not run. Install a Node.js build for this Mac architecture." >&2
  exit 1
fi

for command in xcodebuild xcrun java maestro; do
  require_command "${command}"
done

if [ "${INSTALLED_ONLY}" = false ]; then
  require_command npx
  require_command pod
fi

SIMULATOR_SELECTION="$(xcrun simctl list devices available --json | node -e '
  const fs = require("node:fs");
  const devices = Object.entries(JSON.parse(fs.readFileSync(0, "utf8")).devices)
    .filter(([runtime]) => runtime.startsWith("com.apple.CoreSimulator.SimRuntime.iOS-"))
    .flatMap(([, devices]) => devices)
    .filter((device) => device.isAvailable);
  const id = process.env.IOS_SIMULATOR_UDID;
  const name = process.env.IOS_SIMULATOR_NAME;
  let matches;
  if (id) {
    matches = devices.filter((device) => device.udid === id);
    if (name) matches = matches.filter((device) => device.name === name);
  } else if (name) {
    matches = devices.filter((device) => device.name === name);
  } else {
    matches = devices.filter((device) => device.state === "Booted");
    if (matches.length === 0) {
      matches = devices.filter((device) => device.name === "iPhone 16 Pro");
    }
  }
  if (matches.length !== 1) {
    console.error("Expected exactly one available simulator, found " + matches.length +
      ". Set IOS_SIMULATOR_UDID using xcrun simctl list devices available.");
    process.exit(1);
  }
  console.log(matches[0].udid + " " + matches[0].state);
')"
read -r SIMULATOR_ID SIMULATOR_STATE <<< "${SIMULATOR_SELECTION}"

APP_PATH="ios/build/Build/Products/Release-iphonesimulator/CarIQ.app"
APP_ID="app.cariq.mobile"
export EXPO_PUBLIC_API_URL="${EXPO_PUBLIC_API_URL:-http://127.0.0.1:8000}"
export MAESTRO_DRIVER_STARTUP_TIMEOUT="${MAESTRO_DRIVER_STARTUP_TIMEOUT:-300000}"

echo "Using iOS simulator ${SIMULATOR_ID}"

if [ "${INSTALLED_ONLY}" = false ]; then
  echo "Preparing and building the Release app (cached builds are reused)..."
  npx expo prebuild --platform ios --no-install

  (
    cd ios
    pod install
  )

  # Ad-hoc "Sign to Run Locally": no certificate needed, but the simulator gets the
  # app's entitlements. An unsigned build has none, and expo-secure-store's keychain
  # reads then fail with "A required entitlement isn't present", which leaves the
  # app on its boot spinner.
  xcodebuild \
    -workspace ios/CarIQ.xcworkspace \
    -scheme CarIQ \
    -configuration Release \
    -destination "platform=iOS Simulator,id=${SIMULATOR_ID}" \
    -derivedDataPath ios/build \
    ONLY_ACTIVE_ARCH=YES \
    CODE_SIGN_IDENTITY=- \
    CODE_SIGN_STYLE=Manual \
    DEVELOPMENT_TEAM= \
    -quiet \
    build
fi

# Boot only after the build. On CI a freshly booted simulator stalled every
# xcrun/xcodebuild call in pod install for 13-40 minutes; building against a
# shut-down device avoids that.
if [ "${SIMULATOR_STATE}" != Booted ]; then
  xcrun simctl boot "${SIMULATOR_ID}"
fi
echo "Waiting for simulator boot to finish..."
xcrun simctl bootstatus "${SIMULATOR_ID}" -b

if [ "${INSTALLED_ONLY}" = false ]; then
  xcrun simctl install "${SIMULATOR_ID}" "${APP_PATH}"
fi

if ! xcrun simctl get_app_container "${SIMULATOR_ID}" "${APP_ID}" app; then
  echo "CarIQ is not installed on ${SIMULATOR_ID}. Run npm run test:e2e:ios first." >&2
  exit 1
fi

echo "Starting Maestro (iOS driver timeout: ${MAESTRO_DRIVER_STARTUP_TIMEOUT} ms)..."
echo "The fast path skips the CarIQ build; Maestro may still start its XCUITest driver."
MAESTRO_ARGS=(test --udid "${SIMULATOR_ID}" --no-reinstall-driver)
if [ -n "${E2E_ARTIFACTS:-}" ]; then
  MAESTRO_ARGS+=(--test-output-dir "${E2E_ARTIFACTS}/maestro"
    --format JUNIT --output "${E2E_ARTIFACTS}/maestro.xml")
fi
if [ "${E2E_FLOW:-}" = ".maestro/api" ]; then
  : "${E2E_SIGNUP_EMAIL:?Run npm run test:e2e:ios:api to provision fixtures}"
  : "${E2E_LOGIN_EMAIL:?Missing login fixture}"
  : "${E2E_MAINTENANCE_EMAIL:?Missing maintenance fixture}"
  : "${E2E_GARAGE_EMAIL:?Missing garage fixture}"
  : "${E2E_GARAGE_LAT:?Missing garage search latitude}"
  : "${E2E_GARAGE_LNG:?Missing garage search longitude}"
  : "${E2E_PASSWORD:?Missing test password}"
  MAESTRO_ARGS+=(--env "E2E_SIGNUP_EMAIL=${E2E_SIGNUP_EMAIL}"
    --env "E2E_LOGIN_EMAIL=${E2E_LOGIN_EMAIL}"
    --env "E2E_MAINTENANCE_EMAIL=${E2E_MAINTENANCE_EMAIL}"
    --env "E2E_GARAGE_EMAIL=${E2E_GARAGE_EMAIL}"
    --env "E2E_GARAGE_LAT=${E2E_GARAGE_LAT}"
    --env "E2E_GARAGE_LNG=${E2E_GARAGE_LNG}"
    --env "E2E_PASSWORD=${E2E_PASSWORD}")
fi
if maestro "${MAESTRO_ARGS[@]}" "${E2E_FLOW:-.maestro/register-validation.yaml}"; then
  echo "iOS E2E passed."
else
  status=$?
  echo "Maestro failed (exit ${status}). Inspect ~/.maestro/tests for driver logs and test artifacts." >&2
  exit "${status}"
fi
