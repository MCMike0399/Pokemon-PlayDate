#!/usr/bin/env bash
# Idempotent Playdate cloud VM bootstrap. Safe to re-run. One-line failures.
# -E so the ERR trap fires inside functions.
set -eEuo pipefail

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
  sudo -n DEBIAN_FRONTEND=noninteractive apt-get update -y \
    || fail "apt-get update failed"
  sudo -n DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${missing[@]}" \
    || fail "apt-get install failed for ${missing[*]}"
}

sdk_ready() {
  [[ -x "${SDK_ROOT}/bin/pdc" ]] || return 1
  [[ -x "${SDK_ROOT}/bin/PlaydateSimulator" ]] || return 1
  [[ -x "${SDK_ROOT}/bin/pdutil" ]] || return 1
  [[ -f "${SDK_ROOT}/VERSION.txt" ]] || return 1
  [[ "$(tr -d '[:space:]' < "${SDK_ROOT}/VERSION.txt")" == "${SDK_VERSION}" ]] || return 1
  [[ "$(cat "${MARKER_DIR}/sdk.sha256" 2>/dev/null || true)" == "${SDK_SHA256}" ]]
}

install_sdk() {
  if sdk_ready; then
    return 0
  fi
  local archive stage got
  archive="$(mktemp)"
  stage="$(mktemp -d)"
  trap 'rm -rf "'"${archive}"'" "'"${stage}"'"' EXIT
  curl -fL --retry 3 --retry-delay 2 -o "${archive}" "${SDK_URL}" \
    || fail "download failed for ${SDK_URL}"
  got="$(sha256sum "${archive}" | awk '{print $1}')"
  if [[ "${got}" != "${SDK_SHA256}" ]]; then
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
  trap - EXIT
  mkdir -p "${MARKER_DIR}"
  printf '%s\n' "${SDK_SHA256}" > "${MARKER_DIR}/sdk.sha256"
  sdk_ready || fail "SDK install did not produce pdc, PlaydateSimulator, and pdutil ${SDK_VERSION}"
}

install_sdk_integration() {
  if [[ ! -f /etc/udev/rules.d/50-playdate.rules ]]; then
    sudo -n cp "${SDK_ROOT}/Resources/50-playdate.rules" /etc/udev/rules.d/50-playdate.rules \
      || fail "could not install the Playdate udev rule"
    sudo -n udevadm control --reload-rules >/dev/null 2>&1 || true
  fi
  local config="${HOME}/.Playdate/config"
  local want="SDKRoot=${SDK_ROOT}"
  mkdir -p "${HOME}/.Playdate"
  if [[ "$(cat "${config}" 2>/dev/null || true)" != "${want}" ]]; then
    printf '%s\n' "${want}" > "${config}"
  fi
  link_root_bin "${SDK_ROOT}/bin/pdc" /usr/local/bin/pdc
  link_root_bin "${SDK_ROOT}/bin/pdutil" /usr/local/bin/pdutil
  link_root_bin "${SDK_ROOT}/bin/PlaydateSimulator" /usr/local/bin/PlaydateSimulator
}

link_root_bin() {
  local src="$1" dest="$2"
  if [[ -L "${dest}" && "$(readlink -f "${dest}")" == "$(readlink -f "${src}")" ]]; then
    return 0
  fi
  sudo -n ln -sfn "${src}" "${dest}" || fail "could not link ${dest}"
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
    rm -rf "${VENV_DIR}"
    python3 -m venv "${VENV_DIR}" || fail "python3 -m venv failed"
  fi
  stamp="$(sha256sum "${requirements}" | awk '{print $1}')"
  current="$(cat "${MARKER_DIR}/venv.sha256" 2>/dev/null || true)"
  # A leftover marker must not skip pip when the venv was deleted or has no Pillow.
  if [[ "${current}" != "${stamp}" ]] || ! "${VENV_DIR}/bin/python" -c 'import PIL' >/dev/null 2>&1; then
    "${VENV_DIR}/bin/python" -m pip install --disable-pip-version-check --no-input \
      -r "${requirements}" \
      || fail "pip install of tools/requirements-dev.txt failed"
    mkdir -p "${MARKER_DIR}"
    printf '%s\n' "${stamp}" > "${MARKER_DIR}/venv.sha256"
  fi
}

install_b2w2_cache() {
  # The pin is gitignored. A worktree without it turns 9 pure-host tests
  # into errors (1571/12/57/7 becomes 1565/9/66/7). Publish one shared copy
  # and point this checkout at it so every later worktree can use POKEMON_ENV.
  local repo revision shared checkout
  repo="$(repo_root)"
  revision="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "${repo}/tools/verify_moves/sources.json")"
  shared="${ENV_ROOT}/references/pokeapi/b2w2/${revision}"
  checkout="${repo}/tools/verify_moves/cache/b2w2/${revision}"
  mkdir -p "${shared}" "$(dirname "${checkout}")"
  if [[ -d "${checkout}" && ! -L "${checkout}" && -f "${checkout}/move_changelog.csv" ]]; then
    cp -a --update=none "${checkout}/." "${shared}/"
  fi
  (
    cd "${repo}"
    POKEMON_ENV="${ENV_ROOT}" "${VENV_DIR}/bin/python" - <<'PY'
import hashlib
from tools.verify_moves.fetch_pokeapi import PinnedSources
cached = PinnedSources(fetch=False)
ready = True
for name, spec in cached.manifest["files"].items():
    path = cached.cache / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
        ready = False
        break
if not ready:
    cached = PinnedSources(fetch=True)
    cached.all()
print(cached.cache)
PY
  ) || fail "pinned B2W2 verify_moves cache failed"
  if [[ ! -e "${checkout}" ]]; then
    ln -s "${shared}" "${checkout}"
  elif [[ -L "${checkout}" ]]; then
    ln -sfn "${shared}" "${checkout}"
  fi
  [[ -f "${shared}/move_changelog.csv" ]] \
    || fail "shared verify_moves cache is missing move_changelog.csv"
  [[ -f "${checkout}/move_changelog.csv" ]] \
    || fail "checkout verify_moves cache is missing move_changelog.csv"
}

ensure_ini_line() {
  local ini="$1" key="$2" value="$3" tmp line
  touch "${ini}"
  tmp="$(mktemp)"
  # One copy, above every [section]. A key left under [LastUsed] stays there
  # if we only sed the existing line.
  {
    printf '%s=%s\n' "${key}" "${value}"
    while IFS= read -r line || [[ -n "${line}" ]]; do
      [[ "${line}" == "${key}="* ]] && continue
      printf '%s\n' "${line}"
    done < "${ini}"
  } > "${tmp}"
  if cmp -s "${tmp}" "${ini}"; then
    rm -f "${tmp}"
    return 0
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
  ini_root_has "${ini}" MallocPoolSize "${MALLOC_POOL}" \
    || fail "Simulator ini is missing MallocPoolSize=${MALLOC_POOL} in the root section"
  ini_root_has "${ini}" ShowPerfWarning 0 \
    || fail "Simulator ini is missing ShowPerfWarning=0 in the root section"
  ini_root_has "${ini}" ShowElist 0 \
    || fail "Simulator ini is missing ShowElist=0 in the root section"
}

ini_root_has() {
  local ini="$1" key="$2" value="$3" line seen=0
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ "${line}" == \[* ]] && break
    if [[ "${line}" == "${key}=${value}" ]]; then
      seen=1
    elif [[ "${line}" == "${key}="* ]]; then
      return 1
    fi
  done < "${ini}"
  [[ "${seen}" -eq 1 ]] || return 1
  [[ "$(grep -c "^${key}=" "${ini}")" -eq 1 ]]
}

ensure_display() {
  export DISPLAY="${DISPLAY_NUMBER}"
  if ! xdpyinfo >/dev/null 2>&1; then
    nohup Xvfb "${DISPLAY_NUMBER}" -screen 0 1280x800x24 -ac +extension GLX +render -noreset \
      >/tmp/pokemon-xvfb.log 2>&1 </dev/null &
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
  if ! display_has_wm; then
    nohup openbox --sm-disable >/tmp/pokemon-openbox.log 2>&1 </dev/null &
    local _ try_ok=0
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      if display_has_wm; then
        try_ok=1
        break
      fi
      sleep 0.2
    done
    if [[ "${try_ok}" != 1 ]]; then
      fail "openbox did not claim DISPLAY=${DISPLAY_NUMBER} ($(tail -n 1 /tmp/pokemon-openbox.log 2>/dev/null || echo 'no log'))"
    fi
  fi
}

display_has_wm() {
  # xprop exits 0 when the atom is absent, so the exit code is not a WM check.
  xprop -display "${DISPLAY_NUMBER}" -root _NET_SUPPORTED 2>/dev/null \
    | grep -q '_NET_ACTIVE_WINDOW'
}

source_stamp() {
  local repo="$1"
  (
    cd "${repo}"
    find Source -type f ! -path 'Source/dev/*' -print0 \
      | sort -z \
      | xargs -0 sha256sum \
      | sha256sum \
      | awk '{print $1}'
  )
}

install_parcel_bundle() {
  # Pinned parcel tests skip unless PARCEL_BUNDLE_SOURCE points at a staged
  # build. env.sh exports that variable when this manifest exists.
  local repo stamp current parcel built link next
  repo="$(repo_root)"
  mkdir -p "${ENV_ROOT}/parcel-runs" "${MARKER_DIR}"
  stamp="$(source_stamp "${repo}")"
  current="$(cat "${MARKER_DIR}/parcel-source.sha256" 2>/dev/null || true)"
  if [[ "${current}" == "${stamp}" && -f "${ENV_ROOT}/parcel-bundle/source-manifest.json" ]]; then
    return 0
  fi
  parcel="$(mktemp -d "${ENV_ROOT}/parcel-runs/parcel.XXXXXX")"
  built="${parcel}/bundle"
  PLAYDATE_SDK_PATH="${SDK_ROOT}" PATH="${SDK_ROOT}/bin:${PATH}" \
    "${VENV_DIR}/bin/python" "${repo}/tools/harness/run.py" \
      --build-only --sdk "${SDK_ROOT}" --output "${built}" snapshot \
    || fail "parcel bundle build failed"
  [[ -f "${built}/source-manifest.json" ]] \
    || fail "parcel bundle missing source-manifest.json"
  link="${ENV_ROOT}/parcel-bundle"
  if [[ -e "${link}" && ! -L "${link}" ]]; then
    fail "parcel path exists and is not a symlink: ${link}"
  fi
  next="$(mktemp -u "${ENV_ROOT}/parcel-bundle.next.XXXXXX")"
  ln -sfn "${built}" "${next}"
  mv -Tf "${next}" "${link}"
  printf '%s\n' "${stamp}" > "${MARKER_DIR}/parcel-source.sha256"
}

link_env() {
  local repo target
  repo="$(repo_root)"
  target="${repo}/tools/cloud/env.sh"
  [[ -f "${target}" ]] || fail "missing ${target}"
  ln -sfn "${target}" "${ENV_ROOT}/env.sh"
  local profile tmp
  profile=/etc/profile.d/pokemon-playdate.sh
  tmp="$(mktemp)"
  cat > "${tmp}" <<'EOF'
if [ -f "${HOME}/Developer/Pokemon-PlayDate-env/env.sh" ]; then
  . "${HOME}/Developer/Pokemon-PlayDate-env/env.sh"
fi
EOF
  if ! sudo -n cmp -s "${tmp}" "${profile}"; then
    sudo -n cp "${tmp}" "${profile}" || fail "could not write ${profile}"
  fi
  rm -f "${tmp}"
  # Interactive non-login bash reads bashrc. Login shells use profile.d.
  local bashrc="${HOME}/.bashrc"
  local hook='[ -f "${HOME}/Developer/Pokemon-PlayDate-env/env.sh" ] && . "${HOME}/Developer/Pokemon-PlayDate-env/env.sh"'
  touch "${bashrc}"
  if ! grep -q 'Pokemon-PlayDate-env/env.sh' "${bashrc}"; then
    printf '\n%s\n' "${hook}" >> "${bashrc}"
  fi
}

main() {
  export GIT_TERMINAL_PROMPT=0
  export DEBIAN_FRONTEND=noninteractive
  install_packages
  command -v xdotool >/dev/null || fail "xdotool is not installed"
  command -v openbox >/dev/null || fail "openbox is not installed"
  install_sdk
  install_sdk_integration
  install_pokered
  install_venv
  install_b2w2_cache
  write_simulator_ini
  ensure_display
  install_parcel_bundle
  link_env
  printf 'cloud-bootstrap: ok\n'
}

main "$@"
