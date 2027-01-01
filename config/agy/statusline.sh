#!/usr/bin/env bash
input=$(cat)

git_info=""
folder=""
cwd=$(printf '%s' "$input" | jq -r '.workspace.current_dir // .cwd // empty' 2>/dev/null)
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
  [ -z "$branch" ] && branch=$(printf '%s' "$input" | jq -r '.vcs.branch // empty' 2>/dev/null)
  if [ -n "$branch" ]; then
    dirty=$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null | wc -l | tr -d ' ')
    if [ "${dirty:-0}" -gt 0 ]; then
      git_info=$(printf "\033[33m⎇ %s *%s\033[0m" "$branch" "$dirty")
    else
      git_info=$(printf "\033[32m⎇ %s\033[0m" "$branch")
    fi
  fi
fi

transcript=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
session_id=$(printf '%s' "$input" | jq -r '.session_id // .conversation_id // empty' 2>/dev/null)
proj=$(printf '%s' "$input" | jq -r '.workspace.project_dir // empty' 2>/dev/null)
[ -z "$proj" ] && proj="$cwd"
if [ ! -f "$transcript" ] && [ -n "$session_id" ]; then
  for cand in \
    "$HOME/.gemini/antigravity-cli/brain/$session_id/.system_generated/logs/transcript.jsonl" \
    "$HOME/.gemini/antigravity/brain/$session_id/.system_generated/logs/transcript.jsonl"; do
    [ -f "$cand" ] && transcript="$cand" && break
  done
fi

used_skills=""
used_mcp=""
if [ -f "$transcript" ]; then
  cache_key="${session_id:-$(printf '%s' "$transcript" | cksum | awk '{print $1}')}"
  cache="${XDG_CACHE_HOME:-$HOME/.cache}/agy-statusline/${cache_key}.json"
  mkdir -p "${cache%/*}"
  size=$(stat -f%z "$transcript" 2>/dev/null || stat -c%s "$transcript" 2>/dev/null)
  if [ "$size" != "$(jq -r '.size // -1' "$cache" 2>/dev/null)" ]; then
    # -R + fromjson? survives a partially written trailing line.
    jq -R -n -c --argjson size "${size:-0}" '
      [inputs | fromjson? | select(.type=="PLANNER_RESPONSE") | .tool_calls[]?] as $t
      | {size: $size,
         skills: ([$t[]
           | select(.name=="read_file" or .name=="view_file")
           | (.args.Path // .args.AbsolutePath // "" | gsub("^\"|\"$"; ""))
           | capture("/skills/(?<s_name>[^/]+)/SKILL\\.md$").s_name] | unique),
         mcp: ([$t[] | .name
           | if startswith("mcp__") then (ltrimstr("mcp__") | split("__")[0])
             elif startswith("mcp_") then (ltrimstr("mcp_") | split("_")[0])
             else empty end] | unique)}
    ' "$transcript" > "$cache.tmp.$$" 2>/dev/null && mv "$cache.tmp.$$" "$cache" || rm -f "$cache.tmp.$$"
  fi
  used_skills=$(jq -r '.skills[]?' "$cache" 2>/dev/null)
  used_mcp=$(jq -r '.mcp[]?' "$cache" 2>/dev/null)
fi

agy_cfg="$HOME/.gemini/config/config.json"
plugins_list=""
mcp_cfg=""
[ -s "$HOME/.gemini/config/mcp_config.json" ] && mcp_cfg=$(jq -r '.mcpServers // {} | keys[]' "$HOME/.gemini/config/mcp_config.json" 2>/dev/null)
for mf in "$proj/.agents/mcp_config.json" "$proj/.agent/mcp_config.json"; do
  if [ -s "$mf" ]; then
    extra=$(jq -r '.mcpServers // {} | keys[]' "$mf" 2>/dev/null)
    [ -n "$extra" ] && mcp_cfg="$mcp_cfg
$extra"
  fi
done

for pdir in "$HOME/.gemini/config/plugins"/* "$proj/.agents/plugins"/*; do
  [ -f "$pdir/plugin.json" ] || continue
  dname=$(basename "$pdir")
  enabled=""
  if [ -s "$agy_cfg" ]; then
    enabled=$(jq -r --arg d "$dname" 'if (.plugins[$d].enabled | type) == "boolean" then .plugins[$d].enabled else empty end' "$agy_cfg" 2>/dev/null)
  fi
  if [ -z "$enabled" ]; then
    enabled=$(jq -r '(.disabled // false) | not' "$pdir/plugin.json" 2>/dev/null)
  fi
  if [ "$enabled" = "true" ]; then
    pname=$(jq -r --arg d "$dname" '.name // $d' "$pdir/plugin.json" 2>/dev/null)
    plugins_list="$plugins_list
$pname"
    if [ -s "$pdir/mcp_config.json" ]; then
      pmcp=$(jq -r '.mcpServers // {} | keys[]' "$pdir/mcp_config.json" 2>/dev/null)
      [ -n "$pmcp" ] && mcp_cfg="$mcp_cfg
$pmcp"
    fi
  fi
done

plugins=$(printf '%s\n' "$plugins_list" | grep -v '^$' | sort -u)
mcp=$(printf '%s\n%s\n' "$mcp_cfg" "$used_mcp" | grep -v '^$' | sort -u)

cap_list() { awk 'NR<=4{s=s (NR>1?",":"") $0} NR>4{n++} END{if(n)s=s "+" n; print s}'; }
usage_line=""
s=$(printf '%s\n' "$used_skills" | grep -v '^$' | sed 's/.*://' | sort -u | cap_list)
m=$(printf '%s\n' "$mcp" | grep -v '^$' | cap_list)
p=$(printf '%s\n' "$plugins" | grep -v '^$' | cap_list)
[ -n "$s" ] && usage_line="$usage_line$(printf ' \033[2mskills:\033[0m%s' "$s")"
[ -n "$m" ] && usage_line="$usage_line$(printf ' \033[2mmcp:\033[0m%s' "$m")"
[ -n "$p" ] && usage_line="$usage_line$(printf ' \033[2mplugins:\033[0m%s' "$p")"

now=$(date +%s)
IFS=$'\x1f' read -r model effort used_pct five five_resets week week_resets < <(printf '%s' "$input" | jq -r --argjson now "$now" '
  def ep:
    if type == "number" then floor
    elif type == "string" then (try (sub("\\.[0-9]+"; "") | fromdateiso8601) catch null)
    else null end;
  def pct_used(o):
    if o == null then null
    elif o.used_percentage != null then o.used_percentage
    elif o.remaining_fraction != null then ((1 - o.remaining_fraction) * 100 | if . < 0 then 0 elif . > 100 then 100 else . end)
    else null end;
  def reset_ep(o):
    if o == null then null
    elif (o.resets_at // o.reset_time) != null then ((o.resets_at // o.reset_time) | ep)
    elif (o.reset_in_seconds | type) == "number" then ($now + (o.reset_in_seconds | floor))
    else null end;
  def pick_bucket($q; $pat; $pref):
    if ($q | type) != "object" then null
    else
      ($q | to_entries
        | map(select((.value.disabled // false | not) and (.key | ascii_downcase | test($pat))))) as $m
      | (if $pref != "" then ($m | map(select(.key | ascii_downcase | contains($pref))) | first) else null end)
        // ($m | first)
      | if . != null then .value else null end
    end;
  ((.model.id // .model.display_name // "") | ascii_downcase) as $mlc
  | (if ($mlc | test("claude|sonnet|opus|haiku|gpt|openai|anthropic|(^|[^a-z0-9])(o1|o3|o4)([^a-z0-9]|$)")) then "3p"
     else "gemini" end) as $pref
  | (.rate_limits.five_hour // pick_bucket(.quota; "(^|[-_])5h($|[-_])|five_hour"; $pref)) as $five
  | (.rate_limits.seven_day // pick_bucket(.quota; "weekly|7d|seven_day"; $pref)) as $week
  | [(.model.display_name // .model.id),
     (.model.effort // .effort.level),
     .context_window.used_percentage,
     pct_used($five),
     reset_ep($five),
     pct_used($week),
     reset_ep($week)]
  | map(if . == null then "" else tostring end) | join("\u001f")' 2>/dev/null)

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

parts=()
head_str=""
if [ -n "$model" ] && [ -n "$effort" ]; then
  model_lc=$(printf '%s' "$model" | tr '[:upper:]' '[:lower:]')
  effort_lc=$(printf '%s' "$effort" | tr '[:upper:]' '[:lower:]')
  case "$model_lc" in
    *"($effort_lc)"*) head_str="$model" ;;
    *) head_str="$model $effort" ;;
  esac
else
  head_str="${model}${effort}"
fi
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

task_line=""
if [ -n "$cwd" ] && command -v senpai >/dev/null 2>&1; then
  tmo=""
  command -v timeout >/dev/null 2>&1 && tmo="timeout 2"
  # Hooks do not get the context percentage, so senpai keeps it for its 60% notice.
  out=$($tmo senpai session show --json --root "${repo_top:-$cwd}" --session "$session_id" --context "${session_id:+$used_pct}" 2>/dev/null) &&
    task_line=$(printf '%s' "$out" | jq -r '
      def c(code; s): "\u001b[" + code + "m" + s + "\u001b[0m";
      (if .total > 0 then (.done * 10 / .total | floor) else 0 end) as $n
      | [c("32"; ("▰" * $n) + ("▱" * (10 - $n))) + " \(.done)/\(.total)"]
        + [if .current then c("1;36"; "▶ #\(.current.id) \(.current.short[:40])") elif .total > 0 and .done == .total then c("32"; "✓ all done") else c("2"; "no open task") end]
        + (if .open > 0 then [c("33"; "● \(.open) open")] else [] end)
        + (if .parked > 0 then [c("2"; "⏸ \(.parked) parked")] else [] end)
      | join(" · ")' 2>/dev/null)
fi
if [ -n "$task_line" ]; then
  printf '%s\n' "$task_line"
fi
