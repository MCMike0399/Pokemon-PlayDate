#!/usr/bin/env bash
# Cloud environment smoke. Sources env.sh, then runs the W0-0 checks.
set -euo pipefail

fail() {
  printf 'cloud-smoke: %s\n' "$*" >&2
  exit 1
}

note() { printf 'cloud-smoke: %s\n' "$*"; }

# Newest runs kept even when they are older than a day.
SMOKE_PARCEL_KEEP=5
SMOKE_PARCEL_KEEP_SECONDS=86400

smoke_parcel_root() {
  printf '%s\n' "${HOME}/Developer/Pokemon-PlayDate-env/parcel-runs"
}

smoke_parcel_dir() {
  local root
  root="$(smoke_parcel_root)"
  mkdir -p "${root}"
  mktemp -d "${root}/parcel.XXXXXX"
}

# Held until this process exits. Prune skips a directory it cannot lock.
lock_parcel_dir() {
  local dir="$1"
  exec {SMOKE_PARCEL_FD}>"${dir}/run.lock"
  flock "${SMOKE_PARCEL_FD}"
}

prune_parcel_runs() {
  local root published target now count index dir mtime age rank
  local -a dirs=()
  root="$(smoke_parcel_root)"
  [[ -d "${root}" ]] || return 0
  published=""
  target="${HOME}/Developer/Pokemon-PlayDate-env/parcel-bundle"
  if [[ -e "${target}" ]]; then
    target="$(readlink -f "${target}" 2>/dev/null || true)"
    if [[ -n "${target}" && "$(basename "${target}")" == "bundle" ]]; then
      published="$(dirname "${target}")"
    elif [[ -n "${target}" ]]; then
      published="${target}"
    fi
  fi
  now="$(date +%s)"
  mapfile -t dirs < <(find "${root}" -mindepth 1 -maxdepth 1 -type d -printf '%T@\t%p\n' | sort -n | cut -f2-)
  count="${#dirs[@]}"
  index=0
  for dir in "${dirs[@]}"; do
    [[ -d "${dir}" ]] || continue
    if [[ -n "${published}" && "$(readlink -f "${dir}")" == "$(readlink -f "${published}")" ]]; then
      index=$((index + 1))
      continue
    fi
    mtime="$(stat -c %Y "${dir}")"
    age=$((now - mtime))
    rank=$((count - index - 1))
    index=$((index + 1))
    if [[ "${rank}" -lt "${SMOKE_PARCEL_KEEP}" || "${age}" -lt "${SMOKE_PARCEL_KEEP_SECONDS}" ]]; then
      continue
    fi
    if ! (
      flock -n 9 || exit 1
      rm -rf "${dir}"
    ) 9>"${dir}/run.lock"; then
      continue
    fi
  done
}

publish_parcel_link() {
  local built="$1"
  local env_root="${HOME}/Developer/Pokemon-PlayDate-env"
  local link="${env_root}/parcel-bundle"
  mkdir -p "${env_root}"
  if [[ -e "${link}" && ! -L "${link}" ]]; then
    note "parcel directory already exists and was left in place: ${link}"
    return 0
  fi
  local next
  next="$(mktemp -u "${env_root}/parcel-bundle.next.XXXXXX")"
  ln -sfn "${built}" "${next}"
  mv -Tf "${next}" "${link}"
}

smoke_source_root() {
  printf '%s\n' "${SMOKE_SOURCE_ROOT:-$1}"
}

smoke_bundle_file() {
  local repo="$1"
  printf '%s\n' "${SMOKE_BUNDLE_FILE:-${repo}/PokemonPoC.pdx/main.pdz}"
}

smoke_source_hash() {
  local root
  root="$(smoke_source_root "$1")"
  (
    cd "${root}"
    find Source -type f ! -path 'Source/dev/*' -print0 \
      | sort -z \
      | xargs -0 sha256sum \
      | sha256sum \
      | awk '{print $1}'
  )
}

smoke_bundle_hash() {
  local file
  file="$(smoke_bundle_file "$1")"
  [[ -f "${file}" ]] || return 1
  sha256sum "${file}" | awk '{print $1}'
}

smoke_stamp_path() {
  printf '%s\n' "${HOME}/Developer/Pokemon-PlayDate-env/smoke-last-pass"
}

write_smoke_stamp() {
  local repo="$1" dir tmp
  dir="${HOME}/Developer/Pokemon-PlayDate-env"
  mkdir -p "${dir}"
  tmp="$(mktemp "${dir}/smoke-last-pass.XXXXXX")"
  {
    printf 'source %s\n' "$(smoke_source_hash "${repo}")"
    printf 'bundle %s\n' "$(smoke_bundle_hash "${repo}")"
  } > "${tmp}"
  mv -f "${tmp}" "$(smoke_stamp_path)"
}

smoke_should_skip() {
  local repo="$1" stamp recorded_source recorded_bundle source bundle parcel
  stamp="$(smoke_stamp_path)"
  [[ -f "${stamp}" ]] || return 1
  parcel="${HOME}/Developer/Pokemon-PlayDate-env/parcel-bundle/source-manifest.json"
  [[ -f "${parcel}" ]] || return 1
  recorded_source="$(awk '$1=="source" {print $2}' "${stamp}")"
  recorded_bundle="$(awk '$1=="bundle" {print $2}' "${stamp}")"
  [[ -n "${recorded_source}" && -n "${recorded_bundle}" ]] || return 1
  source="$(smoke_source_hash "${repo}")"
  bundle="$(smoke_bundle_hash "${repo}")" || return 1
  [[ "${source}" == "${recorded_source}" && "${bundle}" == "${recorded_bundle}" ]]
}

SMOKE_FORCE=0
SMOKE_MODE=""
SMOKE_MODE_ARG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) SMOKE_FORCE=1; shift ;;
    --parcel-dir) SMOKE_MODE=parcel-dir; shift ;;
    --publish-parcel) SMOKE_MODE=publish; SMOKE_MODE_ARG="${2:?parcel directory}"; shift 2 ;;
    --prune-parcels) SMOKE_MODE=prune; shift ;;
    --write-stamp) SMOKE_MODE=write-stamp; shift ;;
    --skip-decision) SMOKE_MODE=skip-decision; shift ;;
    *) fail "unknown argument ${1}" ;;
  esac
done
case "${SMOKE_MODE}" in
  parcel-dir) smoke_parcel_dir; exit 0 ;;
  publish) publish_parcel_link "${SMOKE_MODE_ARG}"; exit 0 ;;
  prune) prune_parcel_runs; exit 0 ;;
  write-stamp | skip-decision) ;;
  "") ;;
esac

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [[ "${SMOKE_MODE}" == "write-stamp" ]]; then
  write_smoke_stamp "${REPO}"
  exit 0
fi
if [[ "${SMOKE_MODE}" == "skip-decision" ]]; then
  if [[ "${SMOKE_FORCE}" -eq 0 ]] && smoke_should_skip "${REPO}"; then
    printf 'skip\n'
  else
    printf 'run\n'
  fi
  exit 0
fi

# shellcheck source=tools/cloud/env.sh
. "${REPO}/tools/cloud/env.sh"
cd "${REPO}"

[[ -x "${PLAYDATE_SDK_PATH}/bin/pdc" ]] || fail "pdc not found at ${PLAYDATE_SDK_PATH}/bin/pdc"
[[ -x "${PLAYDATE_SDK_PATH}/bin/PlaydateSimulator" ]] || fail "PlaydateSimulator not found"
[[ -x "${PLAYDATE_SDK_PATH}/bin/pdutil" ]] || fail "pdutil not found"
[[ -f "${PLAYDATE_SDK_PATH}/VERSION.txt" ]] || fail "SDK VERSION.txt missing"
[[ "$(tr -d '[:space:]' < "${PLAYDATE_SDK_PATH}/VERSION.txt")" == "3.1.2" ]] \
  || fail "SDK VERSION.txt is not 3.1.2"
command -v lua5.4 >/dev/null || fail "lua5.4 not on PATH"
xdpyinfo >/dev/null 2>&1 || fail "DISPLAY=${DISPLAY} has no X server"
# xprop exits 0 when the atom is absent. Require the EWMH atom xdotool uses.
xprop -root _NET_SUPPORTED 2>/dev/null | grep -q '_NET_ACTIVE_WINDOW' \
  || fail "DISPLAY=${DISPLAY} has no window manager"

# Later steps still run after a known red step so the report covers each one.
failed=0
bad() { printf 'cloud-smoke: %s\n' "$*" >&2; failed=1; }

prune_parcel_runs
if [[ "${SMOKE_FORCE}" -eq 0 ]] && smoke_should_skip "${REPO}"; then
  note "unchanged source and main.pdz, skip"
  note "ok"
  exit 0
fi

compile_log="$(mktemp)"
trap 'rm -f "${compile_log}"' EXIT
set +e
make compile >"${compile_log}" 2>&1
compile_status=$?
set -e
if [[ "${compile_status}" -eq 0 ]]; then
  note "make compile ok"
else
  bad "make compile failed: $(tail -n 1 "${compile_log}")"
fi

# run.py creates --output itself and rejects a directory that already exists.
parcel="$(smoke_parcel_dir)"
lock_parcel_dir "${parcel}"
parcel_out="${parcel}/bundle"
if python3 tools/harness/run.py --build-only --sdk "${PLAYDATE_SDK_PATH}" --output "${parcel_out}" snapshot; then
  export PARCEL_BUNDLE_SOURCE="${parcel_out}"
  publish_parcel_link "${parcel_out}"
  note "build-only ok ${parcel_out}"
else
  bad "tools/harness/run.py --build-only failed"
fi

if make test-harness; then
  note "make test-harness ok"
else
  bad "make test-harness failed"
fi

if make harness-smoke; then
  note "make harness-smoke ok"
else
  bad "make harness-smoke failed"
fi

# Lua host modules that pass on b456876f once lua5.4 and the pinned pokered
# checkout exist. Twelve other Lua modules stay red for reasons later lanes own
# (Playdate import stub, /tmp/pokered, a missing gap_move_cases module). See
# docs/dev/CLOUD_ENV.md.
lua_modules=(
  tools.tests.test_battle_path
  tools.tests.test_capture_followup
  tools.tests.test_cinnabar_stay_motion
  tools.tests.test_dark_maps
  tools.tests.test_dig
  tools.tests.test_endgame_abilities
  tools.tests.test_fossil_revival
  tools.tests.test_fury_fake_mirror
  tools.tests.test_hidden_items
  tools.tests.test_lane_a_boulder_push_grid
  tools.tests.test_lane_a_seafoam_current
  tools.tests.test_lane_a_seafoam_current_warp
  tools.tests.test_lane_b_coast_scripts
  tools.tests.test_lane_b_searoutes
  tools.tests.test_lane_e_ability_message_order
  tools.tests.test_lane_e_battle_review
  tools.tests.test_lane_e_cerulean_thief_trigger
  tools.tests.test_lane_e_clip_patches
  tools.tests.test_lane_e_counter
  tools.tests.test_lane_e_departed_sprite_release
  tools.tests.test_lane_e_dialog_font
  tools.tests.test_lane_e_effect_message_order
  tools.tests.test_lane_e_hall_continue_boot
  tools.tests.test_lane_e_learn_pages
  tools.tests.test_lane_e_mart_list
  tools.tests.test_lane_e_message_queue
  tools.tests.test_lane_e_mewtwo_continue_actor
  tools.tests.test_lane_e_names
  tools.tests.test_lane_e_nil_player_reentry
  tools.tests.test_lane_e_pallet_fly_alias
  tools.tests.test_lane_e_party_status_type
  tools.tests.test_lane_e_possessive
  tools.tests.test_lane_e_postgame_residency
  tools.tests.test_lane_e_pursuit_switch
  tools.tests.test_lane_e_recoil_ko
  tools.tests.test_lane_e_swap_sfx
  tools.tests.test_lane_e_trainer_fifo
  tools.tests.test_lane_e_trainer_lease
  tools.tests.test_lane_e_type_display_names
  tools.tests.test_lane_e_yes_no_rows
  tools.tests.test_lane_h_fossils
  tools.tests.test_lane_k_champion_rival_starter
  tools.tests.test_lane_k_hof_continue_pallet
  tools.tests.test_lane_k_learn_name
  tools.tests.test_lane_k_message_queue
  tools.tests.test_lane_k_pokered_learnsets
  tools.tests.test_lane_k_shift_slots
  tools.tests.test_lane_k_trainer_movesets
  tools.tests.test_late_kanto_story
  tools.tests.test_link_cable
  tools.tests.test_lorelei_warp_arrival
  tools.tests.test_low_kick_payday_taunt_weather
  tools.tests.test_mewtwo_encounter
  tools.tests.test_play_time
  tools.tests.test_recharge_rampage_freeze
  tools.tests.test_remainder_maps
  tools.tests.test_title_idle
  tools.tests.test_transform
)
if python3 -m unittest "${lua_modules[@]}"; then
  note "lua host subset ok"
else
  bad "lua host subset failed"
fi
if [[ "${failed}" -ne 0 ]]; then
  fail "one or more smoke steps failed"
fi
write_smoke_stamp "${REPO}"
note "ok"
