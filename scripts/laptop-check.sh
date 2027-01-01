max_swap_mb=${LAPTOP_CHECK_MAX_SWAP_MB:-10240}
min_free_gb=${LAPTOP_CHECK_MIN_FREE_GB:-100}
state="$HOME/.local/state/laptop-check"
today=$(date +%F)
mkdir -p "$state"

gui-settings record || echo "laptop-check: the settings changed in apps were not recorded" >&2

notify() {
  local cause=$1 title=$2 message=$3
  if [ "$(cat "$state/$cause" 2>/dev/null || true)" = "$today" ]; then
    return
  fi
  terminal-notifier -group "laptop-check-$cause" -title "$title" -message "$message"
  echo "$today" >"$state/$cause"
}

number() {
  case $2 in
    "" | *[!0-9]*)
      echo "laptop-check: could not read $1" >&2
      exit 1
      ;;
  esac
}

swap_mb=$(sysctl -n vm.swapusage | sed -nE 's/.*used = ([0-9]+)[.,][0-9]+M.*/\1/p')
free_kb=$(df -k /System/Volumes/Data | awk 'NR == 2 { print $4 }')
number "the swap usage" "$swap_mb"
number "the free disk space" "$free_kb"
free_gb=$((free_kb / 1024 / 1024))

if [ "$swap_mb" -ge "$max_swap_mb" ]; then
  largest=$(ps -axo rss=,comm= | sort -rn | awk 'NR == 1 { kb = $1; sub(/^ *[0-9]+ +/, ""); sub(/.*\//, ""); printf "%s (%d GB)", $0, kb / 1048576 }')
  notify swap "Laptop mulai berat" "Swap $((swap_mb / 1024)) GB. Proses terbesar: $largest."
fi
if [ "$free_gb" -lt "$min_free_gb" ]; then
  notify disk "Disk hampir penuh" "Sisa $free_gb GB. Cek volume Docker, worktree dan cache."
fi
