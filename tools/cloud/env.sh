# Source this file. It exports the Playdate cloud environment.
# POSIX sh, so /etc/profile.d (dash) can source it.

if [ -z "${HOME:-}" ]; then
  printf 'cloud-env: HOME is unset\n' >&2
  return 1 2>/dev/null || exit 1
fi

export PLAYDATE_SDK_PATH="${HOME}/Developer/PlaydateSDK"
export POKERED_REFERENCE_DIR="${HOME}/Developer/Pokemon-PlayDate-env/pokered"
export KANTO_REFERENCE="${POKERED_REFERENCE_DIR}"
# This bootstrap owns Xvfb and openbox on :99. The image may already export
# another DISPLAY. Commands that source this file use :99.
export DISPLAY=:99

_path_has() {
  _old_ifs=$IFS
  IFS=:
  _found=0
  for _dir in $PATH; do
    if [ "$_dir" = "$1" ]; then
      _found=1
      break
    fi
  done
  IFS=$_old_ifs
  unset _old_ifs _dir
  [ "$_found" -eq 1 ]
}
_venv_bin="${HOME}/Developer/Pokemon-PlayDate-env/venv/bin"
_sdk_bin="${PLAYDATE_SDK_PATH}/bin"
if ! _path_has "${_venv_bin}"; then
  PATH="${_venv_bin}:${PATH}"
fi
if ! _path_has "${_sdk_bin}"; then
  PATH="${_sdk_bin}:${PATH}"
fi
export PATH
unset -f _path_has
unset _venv_bin _sdk_bin _found

# Shared pin. PinnedSources reads $POKEMON_ENV/references/pokeapi/b2w2/<revision>
# instead of the gitignored tools/verify_moves/cache in whichever checkout is current.
export POKEMON_ENV="${HOME}/Developer/Pokemon-PlayDate-env"
_cache_ready=0
for _pin in "${POKEMON_ENV}/references/pokeapi/b2w2"/*; do
  if [ -f "${_pin}/move_changelog.csv" ]; then
    _cache_ready=1
    break
  fi
done
if [ "${_cache_ready}" -ne 1 ]; then
  printf 'cloud-env: verify_moves cache is missing. Nine pure-host tests error, and 1562 pass, 12 fail, 57 error, 7 skip becomes 1556 pass, 9 fail, 66 error, 7 skip. Run bash tools/cloud/bootstrap.sh.\n' >&2
fi
unset _pin _cache_ready

_parcel="${POKEMON_ENV}/parcel-bundle"
if [ -f "${_parcel}/source-manifest.json" ]; then
  export PARCEL_BUNDLE_SOURCE="${_parcel}"
else
  printf 'cloud-env: PARCEL_BUNDLE_SOURCE is unset. Four pinned parcel tests skip, and the pure-host reading becomes 1562 pass, 12 fail, 53 error, 11 skip. Run bash tools/cloud/bootstrap.sh.\n' >&2
fi
unset _parcel
