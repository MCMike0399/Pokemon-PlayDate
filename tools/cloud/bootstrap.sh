#!/usr/bin/env bash
# Idempotent Playdate cloud VM bootstrap. Safe to re-run. One-line failures.
set -euo pipefail

SDK_URL="https://download.panic.com/playdate_sdk/Linux/PlaydateSDK-3.1.2.tar.gz"
SDK_SHA256="7e3d912611e82f79007afd2a3a9e68a19c8bfc7025b5f761805f21368470d793"
SDK_VERSION="3.1.2"
POKERED_URL="https://github.com/pret/pokered.git"
POKERED_SHA="af519899719f0754965776faac0e836a3b906e6d"
MALLOC_POOL="16645684"
DISPLAY_NUMBER=":99"

DEV_ROOT="${HOME}/Developer"
SDK_ROOT="${DEV_ROOT}/PlaydateSDK"
ENV_ROOT="${DEV_ROOT}/Pokemon-PlayDate-env"
POKERED_DIR="${ENV_ROOT}/pokered"
VENV_DIR="${ENV_ROOT}/venv"
MARKER_DIR="${ENV_ROOT}/markers"

APT_PACKAGES=(
  ca-certificates
  curl
  git
  python3
  python3-venv
  python3-pip
  lua5.4
  xvfb
  xdotool
  x11-utils
  openbox
  ffmpeg
  libwebkit2gtk-4.1-0
  libjavascriptcoregtk-4.1-0
  libgtk-3-0t64
  libunwind8
  libpng16-16t64
  zlib1g
  desktop-file-utils
  shared-mime-info
  xdg-utils
  udev
  hicolor-icon-theme
)

fail() {
  trap - ERR
  printf 'cloud-bootstrap: %s\n' "$*" >&2
  exit 1
}

trap 'fail "command failed at line ${LINENO}"' ERR

repo_root() {
  cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd
}

pkg_installed() {
  dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'
}

install_packages() {
  local missing=()
  local package
  for package in "${APT_PACKAGES[@]}"; do
    if ! pkg_installed "$package"; then
      missing+=("$package")
    fi
  done
  if [[ ${#missing[@]} -eq 0 ]]; then
    return 0
  fi
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -y \
    || fail "apt-get update failed"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${missing[@]}" \
    || fail "apt-get install failed for ${missing[*]}"
}

sdk_ready() {
  [[ -x "${SDK_ROOT}/bin/pdc" ]] \
    && [[ -x "${SDK_ROOT}/bin/PlaydateSimulator" ]] \
    && [[ -x "${SDK_ROOT}/bin/pdutil" ]] \
    && [[ "$(tr -d '[:space:]' < "${SDK_ROOT}/VERSION.txt")" == "${SDK_VERSION}" ]] \
    && [[ "$(cat "${MARKER_DIR}/sdk.sha256" 2>/dev/null || true)" == "${SDK_SHA256}" ]]
}

install_sdk() {
  if sdk_ready; then
    return 0
  fi
  local archive stage got
  archive="$(mktemp)"
  stage="$(mktemp -d)"
  curl -fL --retry 3 --retry-delay 2 -o "${archive}" "${SDK_URL}" \
    || fail "download failed for ${SDK_URL}"
  got="$(sha256sum "${archive}" | awk '{print $1}')"
  if [[ "${got}" != "${SDK_SHA256}" ]]; then
    rm -f "${archive}"
    fail "sha256 mismatch for ${SDK_URL}: got ${got}"
  fi
  tar -xzf "${archive}" -C "${stage}" \
    || fail "failed to extract Playdate SDK tarball"
  [[ -x "${stage}/PlaydateSDK-${SDK_VERSION}/bin/pdc" ]] \
    || fail "tarball missing bin/pdc"
  rm -rf "${SDK_ROOT}"
  mkdir -p "${DEV_ROOT}"
  mv "${stage}/PlaydateSDK-${SDK_VERSION}" "${SDK_ROOT}"
  rm -rf "${archive}" "${stage}"
  mkdir -p "${MARKER_DIR}"
  printf '%s\n' "${SDK_SHA256}" > "${MARKER_DIR}/sdk.sha256"
  sdk_ready || fail "SDK install did not produce pdc, PlaydateSimulator, and pdutil ${SDK_VERSION}"
}

install_sdk_integration() {
  if [[ ! -f /etc/udev/rules.d/50-playdate.rules ]]; then
    sudo cp "${SDK_ROOT}/Resources/50-playdate.rules" /etc/udev/rules.d/50-playdate.rules \
      || fail "could not install the Playdate udev rule"
    sudo udevadm control --reload-rules >/dev/null 2>&1 || true
  fi
  local config="${HOME}/.Playdate/config"
  local want="SDKRoot=${SDK_ROOT}"
  mkdir -p "${HOME}/.Playdate"
  if [[ "$(cat "${config}" 2>/dev/null || true)" != "${want}" ]]; then
    printf '%s\n' "${want}" > "${config}"
  fi
  sudo ln -sfn "${SDK_ROOT}/bin/pdc" /usr/local/bin/pdc
  sudo ln -sfn "${SDK_ROOT}/bin/pdutil" /usr/local/bin/pdutil
  sudo ln -sfn "${SDK_ROOT}/bin/PlaydateSimulator" /usr/local/bin/PlaydateSimulator
}

install_pokered() {
  mkdir -p "${ENV_ROOT}"
  if [[ -e "${POKERED_DIR}" && ! -d "${POKERED_DIR}/.git" ]]; then
    fail "pokered path exists and is not a git checkout: ${POKERED_DIR}"
  fi
  if [[ ! -d "${POKERED_DIR}/.git" ]]; then
    mkdir -p "${POKERED_DIR}"
    git -C "${POKERED_DIR}" init -q
    git -C "${POKERED_DIR}" remote add origin "${POKERED_URL}"
  fi
  local head
  head="$(git -C "${POKERED_DIR}" rev-parse HEAD 2>/dev/null || true)"
  if [[ "${head}" != "${POKERED_SHA}" ]]; then
    if ! git -C "${POKERED_DIR}" cat-file -e "${POKERED_SHA}^{commit}" 2>/dev/null; then
      git -C "${POKERED_DIR}" fetch --depth 1 origin "${POKERED_SHA}" \
        || fail "pokered fetch of ${POKERED_SHA} failed"
    fi
    git -C "${POKERED_DIR}" checkout --detach --force "${POKERED_SHA}" \
      || fail "pokered checkout of ${POKERED_SHA} failed"
  fi
  head="$(git -C "${POKERED_DIR}" rev-parse HEAD)"
  [[ "${head}" == "${POKERED_SHA}" ]] || fail "pokered HEAD is ${head}"
}

install_venv() {
  local repo requirements stamp current
  repo="$(repo_root)"
  requirements="${repo}/tools/requirements-dev.txt"
  [[ -f "${requirements}" ]] || fail "missing ${requirements}"
  if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    python3 -m venv "${VENV_DIR}" || fail "python3 -m venv failed"
  fi
  stamp="$(sha256sum "${requirements}" | awk '{print $1}')"
  current="$(cat "${MARKER_DIR}/venv.sha256" 2>/dev/null || true)"
  if [[ "${current}" != "${stamp}" ]]; then
    "${VENV_DIR}/bin/python" -m pip install --disable-pip-version-check --no-input \
      -r "${requirements}" \
      || fail "pip install of tools/requirements-dev.txt failed"
    mkdir -p "${MARKER_DIR}"
    printf '%s\n' "${stamp}" > "${MARKER_DIR}/venv.sha256"
  fi
}

install_b2w2_cache() {
  local repo
  repo="$(repo_root)"
  (
    cd "${repo}"
    "${VENV_DIR}/bin/python" - <<'PY'
from tools.verify_moves.fetch_pokeapi import PinnedSources
sources = PinnedSources(fetch=True)
sources.all()
print(sources.cache)
PY
  ) || fail "pinned B2W2 verify_moves cache failed"
}

ensure_ini_line() {
  local ini="$1" key="$2" value="$3" tmp
  touch "${ini}"
  if grep -q "^${key}=${value}$" "${ini}"; then
    return 0
  fi
  tmp="$(mktemp)"
  if grep -q "^${key}=" "${ini}"; then
    sed "s/^${key}=.*/${key}=${value}/" "${ini}" > "${tmp}"
  else
    # Keep the key in the root section. Appending would place it under [LastUsed].
    printf '%s=%s\n' "${key}" "${value}" | cat - "${ini}" > "${tmp}"
  fi
  mv "${tmp}" "${ini}"
}

write_simulator_ini() {
  local ini_dir ini
  ini_dir="${HOME}/.config/Playdate Simulator"
  ini="${ini_dir}/Playdate Simulator.ini"
  mkdir -p "${ini_dir}"
  # These are the flags the Simulator writes when its first-run dialogs are
  # dismissed. ShowPerfWarning hides "Heads up!". ShowElist hides the developer
  # email dialog. The pool line is what tools/harness/run.py requires.
  ensure_ini_line "${ini}" MallocPoolSize "${MALLOC_POOL}"
  ensure_ini_line "${ini}" ShowPerfWarning 0
  ensure_ini_line "${ini}" ShowElist 0
  grep -q "^MallocPoolSize=${MALLOC_POOL}$" "${ini}" \
    || fail "Simulator ini is missing MallocPoolSize=${MALLOC_POOL}"
  grep -q '^ShowPerfWarning=0$' "${ini}" \
    || fail "Simulator ini is missing ShowPerfWarning=0"
  grep -q '^ShowElist=0$' "${ini}" \
    || fail "Simulator ini is missing ShowElist=0"
}

ensure_display() {
  export DISPLAY="${DISPLAY_NUMBER}"
  if ! xdpyinfo >/dev/null 2>&1; then
    nohup Xvfb "${DISPLAY_NUMBER}" -screen 0 1280x800x24 -ac +extension GLX +render -noreset \
      >/tmp/pokemon-xvfb.log 2>&1 &
    local _ try_ok=0
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
      if xdpyinfo >/dev/null 2>&1; then
        try_ok=1
        break
      fi
      sleep 0.2
    done
    if [[ "${try_ok}" != 1 ]]; then
      fail "Xvfb did not open DISPLAY=${DISPLAY_NUMBER} ($(tail -n 1 /tmp/pokemon-xvfb.log 2>/dev/null || echo 'no log'))"
    fi
  fi
  if ! pgrep -x openbox >/dev/null 2>&1; then
    nohup openbox --sm-disable >/tmp/pokemon-openbox.log 2>&1 &
    sleep 0.3
  fi
  pgrep -x openbox >/dev/null 2>&1 \
    || fail "openbox did not stay running on DISPLAY=${DISPLAY_NUMBER} ($(tail -n 1 /tmp/pokemon-openbox.log 2>/dev/null || echo 'no log'))"
}

link_env() {
  local repo target
  repo="$(repo_root)"
  target="${repo}/tools/cloud/env.sh"
  [[ -f "${target}" ]] || fail "missing ${target}"
  ln -sfn "${target}" "${ENV_ROOT}/env.sh"
  sudo tee /etc/profile.d/pokemon-playdate.sh >/dev/null <<'EOF'
if [ -f "${HOME}/Developer/Pokemon-PlayDate-env/env.sh" ]; then
  . "${HOME}/Developer/Pokemon-PlayDate-env/env.sh"
fi
EOF
}

main() {
  export GIT_TERMINAL_PROMPT=0
  export DEBIAN_FRONTEND=noninteractive
  install_packages
  install_sdk
  install_sdk_integration
  install_pokered
  install_venv
  install_b2w2_cache
  write_simulator_ini
  ensure_display
  link_env
  printf 'cloud-bootstrap: ok\n'
}

main "$@"
