#!/usr/bin/env bash
input=$(cat)
# Cache the official rate limits for agent sessions (usage-threshold rule).
# Only write when present so a limit-less render never clobbers a good cache.
rl=$(echo "$input" | jq -c '.rate_limits | select(. != null) | . + {cached_at: now}' 2>/dev/null)
# Atomic write: a concurrent render must never expose a half-written cache to
# the usage-threshold automation that reads this file.
if [ -n "$rl" ]; then
  printf '%s\n' "$rl" > "$HOME/.claude/rate-limits-cache.json.tmp.$$" &&
    mv "$HOME/.claude/rate-limits-cache.json.tmp.$$" "$HOME/.claude/rate-limits-cache.json"
fi
git_info=""
folder=""
cwd=$(echo "$input" | jq -r '.workspace.current_dir // .cwd // empty')
if [ -n "$cwd" ]; then
  repo_top=$(git -C "$cwd" --no-optional-locks rev-parse --show-toplevel 2>/dev/null)
  if [ -n "$repo_top" ]; then
    folder=${repo_top##*/}
    below=$(git -C "$cwd" --no-optional-locks rev-parse --show-prefix 2>/dev/null)
    below=${below%/}
    [ "${#below}" -gt 30 ] && below="…${below: -29}"
    [ -n "$below" ] && folder="$folder / $below"
  else
    case "$cwd" in
      "$HOME") folder="~" ;;
      "$HOME"/*) folder="~${cwd#"$HOME"}" ;;
      *) folder=$cwd ;;
    esac
  fi
  branch=$(git -C "$cwd" --no-optional-locks rev-parse --abbrev-ref HEAD 2>/dev/null)
  if [ -n "$branch" ]; then
    dirty=$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null | wc -l | tr -d ' ')
    if [ "$dirty" -gt 0 ]; then
      git_info=$(printf "\033[33m⎇ %s *%s\033[0m" "$branch" "$dirty")
    else
      git_info=$(printf "\033[32m⎇ %s\033[0m" "$branch")
    fi
  fi
fi
#   plugins: enabledPlugins=true across user+project+local settings (hook plugins
#            like caveman/ponytail are active every prompt yet never appear in the
#            transcript, so this must come from config, not usage).
#   mcp:     configured servers (~/.claude.json + project .mcp.json) UNION servers
#            actually called this session (claude.ai connectors live in no local
#            config, so usage is the only way to see them).
#   skills:  Skill-tool invocations this session (everything *available* is ~100
#            names — unrenderable; usage is the meaningful "active" set).
# ponytail: full re-parse on growth; switch to byte-offset incremental if huge
# transcripts ever make this slow.
transcript=$(echo "$input" | jq -r '.transcript_path // empty')
proj=$(echo "$input" | jq -r '.workspace.project_dir // empty')
used_skills="" used_mcp=""
if [ -f "$transcript" ]; then
  cache="$HOME/.claude/statusline-usage-cache/$(basename "$transcript" .jsonl).json"
  mkdir -p "${cache%/*}"
  size=$(stat -f%z "$transcript" 2>/dev/null || stat -c%s "$transcript" 2>/dev/null)
  if [ "$size" != "$(jq -r '.size // -1' "$cache" 2>/dev/null)" ]; then
    # -R + fromjson? survives a partially written trailing line.
    jq -R -n -c --argjson size "${size:-0}" '
      [inputs | fromjson? | select(.type=="assistant")
       | .message.content[]? | select(.type=="tool_use")] as $t
      | {size: $size,
         skills: ([$t[] | select(.name=="Skill") | .input.skill? // empty] | unique),
         mcp: ([$t[] | .name | select(startswith("mcp__"))
               | ltrimstr("mcp__") | split("__")[0]] | unique)}
    ' "$transcript" > "$cache.tmp.$$" 2>/dev/null && mv "$cache.tmp.$$" "$cache" || rm -f "$cache.tmp.$$"
  fi
  used_skills=$(jq -r '.skills[]?' "$cache" 2>/dev/null)
  used_mcp=$(jq -r '.mcp[]?' "$cache" 2>/dev/null)
fi
settings_files=()
for f in "$HOME/.claude/settings.json" "$proj/.claude/settings.json" "$proj/.claude/settings.local.json"; do
  [ -f "$f" ] && settings_files+=("$f")
done
plugins=""
if [ ${#settings_files[@]} -gt 0 ]; then
  plugins=$(jq -rs 'map(.enabledPlugins // {}) | add // {}
    | to_entries[] | select(.value) | .key | split("@")[0]' "${settings_files[@]}" 2>/dev/null | sort -u)
fi
mcp_cfg=$(jq -r '.mcpServers // {} | keys[]' "$HOME/.claude.json" 2>/dev/null)
[ -f "$proj/.mcp.json" ] && mcp_cfg="$mcp_cfg
$(jq -r '.mcpServers // {} | keys[]' "$proj/.mcp.json" 2>/dev/null)"
mcp=$(printf '%s\n%s\n' "$mcp_cfg" "$used_mcp" | grep -v '^$' | sort -u)
cap_list() { awk 'NR<=4{s=s (NR>1?",":"") $0} NR>4{n++} END{if(n)s=s "+" n; print s}'; }
usage_line=""
s=$(printf '%s\n' "$used_skills" | grep -v '^$' | sed 's/.*://' | sort -u | cap_list)
m=$(printf '%s\n' "$mcp" | grep -v '^$' | cap_list)
p=$(printf '%s\n' "$plugins" | grep -v '^$' | cap_list)
[ -n "$s" ] && usage_line="$usage_line$(printf ' \033[2mskills:\033[0m%s' "$s")"
[ -n "$m" ] && usage_line="$usage_line$(printf ' \033[2mmcp:\033[0m%s' "$m")"
[ -n "$p" ] && usage_line="$usage_line$(printf ' \033[2mplugins:\033[0m%s' "$p")"
IFS=$'\x1f' read -r model effort used_pct five five_resets week week_resets < <(echo "$input" | jq -r '
  def ep: if type == "number" then floor
    elif type == "string" then (try (sub("\\.[0-9]+"; "") | fromdateiso8601) catch null)
    else null end;
  [.model.display_name, .effort.level, .context_window.used_percentage,
   .rate_limits.five_hour.used_percentage, (.rate_limits.five_hour.resets_at | ep),
   .rate_limits.seven_day.used_percentage, (.rate_limits.seven_day.resets_at | ep)]
  | map(if . == null then "" else tostring end) | join("\u001f")' 2>/dev/null)
# Hooks do not get the context percentage, so galdr handoff --hook reads it from this file.
session=$(echo "$input" | jq -r '.session_id // empty | gsub("[^A-Za-z0-9_-]"; "_")' 2>/dev/null)
if [ -n "$session" ] && [ -n "$used_pct" ]; then
  context_dir="${XDG_CACHE_HOME:-$HOME/.cache}/galdr/context"
  mkdir -p "$context_dir" && printf '%s' "$used_pct" > "$context_dir/.$session.$$" &&
    mv "$context_dir/.$session.$$" "$context_dir/$session"
fi
meter() {
  local p n c i bar=""
  p=$(printf '%.0f' "$2")
  n=$(( (p * 5 + 50) / 100 ))
  [ "$n" -lt 0 ] && n=0
  [ "$n" -gt 5 ] && n=5
  for i in 1 2 3 4 5; do
    if [ "$i" -le "$n" ]; then bar="${bar}▰"; else bar="${bar}▱"; fi
  done
  c=32
  [ "$p" -ge 50 ] && c=33
  [ "$p" -ge 80 ] && c=31
  printf '%s \033[%sm%s %s%%\033[0m' "$1" "$c" "$bar" "$p"
}
now=$(date +%s)
parts=()
head_str="${model}${model:+${effort:+ }}${effort}"
[ -n "$head_str" ] && parts+=("$(printf '\033[36m%s\033[0m' "$head_str")")
[ -n "$used_pct" ] && parts+=("$(meter ctx "$used_pct")")
if [ -n "$five" ]; then
  part=$(meter 5h "$five")
  if [ -n "$five_resets" ] && [ $(( five_resets - now )) -gt 0 ]; then
    mins_left=$(( (five_resets - now) / 60 ))
    if [ "$mins_left" -ge 60 ]; then
      part="${part} ↻$(( mins_left / 60 ))h$(( mins_left % 60 ))m"
    else
      part="${part} ↻${mins_left}m"
    fi
  fi
  parts+=("$part")
fi
if [ -n "$week" ]; then
  part=$(meter 7d "$week")
  secs_left=$(( ${week_resets:-0} - now ))
  if [ -n "$week_resets" ] && [ "$secs_left" -gt 0 ] && [ "$secs_left" -le 604800 ]; then
    when=$(date -r "$week_resets" '+%w %H:%M' 2>/dev/null || date -d "@$week_resets" '+%w %H:%M' 2>/dev/null)
    days=(Sun Mon Tue Wed Thu Fri Sat)
    [ -n "$when" ] && part="${part} ↻${days[${when%% *}]} ${when#* }"
  fi
  parts+=("$part")
fi
folder_part=""
[ -n "$folder" ] && folder_part=$(printf '\033[1m▸ %s\033[0m' "$folder")
place="${folder_part}${folder_part:+${git_info:+ }}${git_info}"
[ -n "$place" ] && parts+=("$place")
line1=""
for part in "${parts[@]}"; do
  line1="${line1:+$line1$(printf '\033[2m · \033[0m')}$part"
done
printf '%s\n' "$line1"
[ -n "$usage_line" ] && printf '%s\n' "${usage_line# }"
galdr_line=""
if [ -n "$cwd" ] && command -v galdr >/dev/null 2>&1; then
  tmo=""
  command -v timeout >/dev/null 2>&1 && tmo="timeout 2"
  if out=$($tmo galdr status --json --root "${repo_top:-$cwd}" --session "$session" 2>&1); then
    galdr_line=$(printf '%s' "$out" | jq -r '
      def c(code; s): "\u001b[" + code + "m" + s + "\u001b[0m";
      def current:
        if .current == null then (if .total > 0 and .done == .total then c("32"; "✓ all done") else c("2"; "no open task") end)
        else "#\(.current.id) \(.current.short[:40])" as $task
          | if .current.status == "done" then c("32"; "✓ " + $task)
            elif .current.status == "waiting" or .current.status == "blocked" then c("33"; "◐ " + $task)
            else c("1;36"; "▶ " + $task) end
        end;
      (if .total > 0 then (.done * 10 / .total | floor) else 0 end) as $n
      | [c("32"; ("▰" * $n) + ("▱" * (10 - $n))) + " \(.done)/\(.total)"]
        + (if .phase then ["phase " + (if (.phases // 0) > 0 then "\(.phase.id)/\(.phases) (\(.phase.done)/\(.phase.total))" else "\(.phase.id) \(.phase.done)/\(.phase.total)" end)] else [] end)
        + [current]
        + (if .open > 0 then [c("33"; "● \(.open) open")] else [] end)
        + (if .parked > 0 then [c("2"; "⏸ \(.parked) parked")] else [] end)
      | join(" · ")' 2>/dev/null)
  else
    reason=$(printf '%s' "${out%%$'\n'*}" | tr -d '[:cntrl:]')
    reason=${reason#galdr status: }
    galdr_line=$(printf '\033[31mgaldr status failed%s\033[0m' "${reason:+: ${reason:0:160}}")
  fi
fi
if [ -n "$galdr_line" ]; then
  printf '%s\n' "$galdr_line"
fi
