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

_parcel="${HOME}/Developer/Pokemon-PlayDate-env/parcel-bundle"
if [ -f "${_parcel}/source-manifest.json" ]; then
  export PARCEL_BUNDLE_SOURCE="${_parcel}"
fi
unset _parcel
