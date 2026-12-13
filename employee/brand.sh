# shellcheck shell=bash
# Dealora on a terminal: her colours, the logo with Dora beside it, a short opening animation, a
# step that runs quietly behind a spinner, and an arrow-key menu. Used by install.sh, bin/dealora
# and employee/setup.sh.
#
# Bash 3.2 (macOS's own) and up, and nothing else: no Python, no tput needed. Without a terminal (a
# pipe, a log, CI) it prints plain lines and never moves the cursor; NO_COLOR drops the colours;
# DEALORA_NO_ANIMATION=1 (and CI) show the logo without moving it. Dora is drawn as on the website
# and in the workbench, an indigo rounded square with two white eyes, two pixels to a character
# cell. Everything it slices is ASCII, so a terminal without a UTF-8 locale gets the same picture.
#
# install.sh runs before anything else is downloaded, so it carries a copy of everything between
# the brand markers below; employee/tests/test_brand.py keeps the two the same.

# >>> brand
DL_TTY=0 DL_COLOR=0 DL_TRUE=0 DL_ANIMATE=0 DL_WIDTH=80
DL_R='' DL_BOLD='' DL_DIM='' DL_ACCENT='' DL_SOFT='' DL_GREEN='' DL_RED='' DL_YELLOW=''
DL_E='' DL_LINE='' DL_PICK=0
DL_DORA=() DL_SEG=() DL_FLASH=() DL_TAG=()
DL_AT=(0 8 16 24 32 41 49 57)     # where each letter of DEALORA starts in a row of the logo
# The logo in the ANSI Shadow lettering, written in ASCII (dl_glyph turns it into box drawing).
DL_ROWS=(
  '######7 #######7 #####7 ##7      ######7 ######7  #####7 '
  '##F==##7##F====J##F==##7##|     ##F===##7##F==##7##F==##7'
  '##|  ##|#####7  #######|##|     ##|   ##|######FJ#######|'
  '##|  ##|##F==J  ##F==##|##|     ##|   ##|##F==##7##F==##|'
  '######FJ#######7##|  ##|#######7L######FJ##|  ##|##|  ##|'
  'L=====J L======JL=J  L=JL======J L=====J L=J  L=JL=J  L=J'
)
# Dora, 16 x 14 pixels: b her body, h its light edge, l its shadow, . nothing (eyes come on top).
DL_BODY=(
  '...bbbbbbbbbb...' '.bbbhhhhhhhhbbb.' '.bhhbbbbbbbbbbb.' 'bhbbbbbbbbbbbbbb'
  'bhbbbbbbbbbbbbbl' 'bhbbbbbbbbbbbbbl' 'bhbbbbbbbbbbbbbl' 'bbbbbbbbbbbbbbbl'
  'bbbbbbbbbbbbbbbl' 'bbbbbbbbbbbbbbbl' 'bbbbbbbbbbbbbbbl' '.bbbbbbbbbbbbbb.'
  '.llllllllllllll.' '...llllllllll...'
)

# What this terminal can do. Call once, before anything else here.
dl_init() {
  if [ -t 1 ] && [ "${TERM:-dumb}" != dumb ]; then DL_TTY=1; fi
  if [ "$DL_TTY" = 1 ] && [ -z "${NO_COLOR:-}" ]; then DL_COLOR=1; fi
  case "${COLORTERM:-}" in truecolor|24bit) DL_TRUE=1 ;; esac
  case "${TERM_PROGRAM:-}" in iTerm.app|vscode|WezTerm|ghostty) DL_TRUE=1 ;; esac
  if [ "$DL_COLOR" = 1 ] && [ -z "${DEALORA_NO_ANIMATION:-}" ] && [ -z "${CI:-}" ]; then DL_ANIMATE=1; fi
  DL_WIDTH="${COLUMNS:-}"
  if [ -z "$DL_WIDTH" ] && [ "$DL_TTY" = 1 ]; then
    DL_WIDTH="$(stty size 2>/dev/null < /dev/tty | sed -n 's/^[0-9]* \([0-9][0-9]*\)$/\1/p' || true)"
  fi
  case "$DL_WIDTH" in ''|*[!0-9]*) DL_WIDTH=80 ;; esac
  if [ "$DL_COLOR" = 1 ]; then
    DL_R=$'\033[0m' DL_BOLD=$'\033[1m' DL_DIM=$'\033[2m'
    dl_esc 38 h; DL_ACCENT="$DL_E"
    dl_esc 38 b; DL_SOFT="$DL_E"
    DL_GREEN=$'\033[32m' DL_RED=$'\033[31m' DL_YELLOW=$'\033[33m'
  fi
}

# DL_E: the escape for one of her colours, as foreground (38) or background (48).
dl_esc() {
  local rgb n
  case "$2" in
    b) rgb='110;112;246' n=63 ;;     # indigo: her body
    h) rgb='163;165;255' n=147 ;;    # its light edge
    l) rgb='77;75;208' n=62 ;;       # its shadow
    d) rgb='53;50;146' n=60 ;;       # the logo's shadow
    w) rgb='255;255;255' n=231 ;;    # her eyes, and a letter as it lights up
    *) rgb='126;231;255' n=117 ;;    # c: cyan
  esac
  if [ "$DL_TRUE" = 1 ]; then DL_E=$'\033['"$1;2;${rgb}m"; else DL_E=$'\033['"$1;5;${n}m"; fi
}

# DL_E: the logo's colour at column $1 (of 57): lavender, then indigo, then cyan.
dl_shade() {
  local col="$1" r g b
  if [ "$DL_TRUE" = 1 ]; then
    if [ "$col" -lt 28 ]; then
      r=$((163 - 53 * col / 28)) g=$((165 - 53 * col / 28)) b=$((255 - 9 * col / 28))
    else
      r=$((110 + 16 * (col - 28) / 28)) g=$((112 + 119 * (col - 28) / 28)) b=$((246 + 9 * (col - 28) / 28))
    fi
    DL_E=$'\033['"38;2;$r;$g;${b}m"
  else
    local steps=(147 147 141 105 105 69 69 75 75 81 117 117)
    DL_E=$'\033['"38;5;${steps[$((col * 12 / 57))]}m"
  fi
}

# DL_E: one character of the logo's ASCII spelling, drawn.
dl_glyph() {
  case "$1" in
    '#') DL_E='█' ;; '=') DL_E='═' ;; '|') DL_E='║' ;; 7) DL_E='╗' ;;
    F) DL_E='╔' ;; J) DL_E='╝' ;; L) DL_E='╚' ;; *) DL_E=' ' ;;
  esac
}

# DL_DORA: her seven lines, with her eyes open, shut, or looking right (at the logo).
dl_dora() {
  local eyes="$1" rows=() y x c top bottom t b fg line
  for ((y = 0; y < 14; y++)); do rows[y]="${DL_BODY[y]}"; done
  case "$eyes" in
    shut) for x in 4 5 10 11; do rows[7]="${rows[7]:0:x}w${rows[7]:x+1}"; done ;;
    *)
      local shift=0
      if [ "$eyes" = right ]; then shift=1; fi
      for ((y = 5; y < 9; y++)); do
        for x in 4 5 10 11; do c=$((x + shift)); rows[y]="${rows[y]:0:c}w${rows[y]:c+1}"; done
      done ;;
  esac
  DL_DORA=()
  for ((y = 0; y < 7; y++)); do
    top="${rows[2 * y]}" bottom="${rows[2 * y + 1]}" line=''
    for ((x = 0; x < 16; x++)); do
      t="${top:x:1}" b="${bottom:x:1}"
      if [ "$t" = . ] && [ "$b" = . ]; then line="$line$DL_R "
      elif [ "$t" = . ]; then dl_esc 38 "$b"; line="$line$DL_R${DL_E}▄"
      elif [ "$b" = . ]; then dl_esc 38 "$t"; line="$line$DL_R${DL_E}▀"
      elif [ "$t" = "$b" ]; then dl_esc 38 "$t"; line="$line$DL_R${DL_E}█"
      else dl_esc 38 "$t"; fg="$DL_E"; dl_esc 48 "$b"; line="$line$DL_R$fg${DL_E}▀"
      fi
    done
    DL_DORA[y]="$line$DL_R"
  done
}

# DL_SEG and DL_FLASH: each letter of each row of the logo, in its colours and lit up white.
dl_letters() {
  local r k x start end ch line flash
  for ((r = 0; r < 6; r++)); do
    for ((k = 0; k < 7; k++)); do
      start="${DL_AT[k]}" end="${DL_AT[k + 1]}" line='' flash=''
      for ((x = start; x < end; x++)); do
        ch="${DL_ROWS[r]:x:1}"
        if [ "$DL_COLOR" = 1 ]; then
          if [ "$ch" = '#' ]; then dl_shade "$x"; else dl_esc 38 d; fi
          line="$line$DL_E"
        fi
        dl_glyph "$ch"
        line="$line$DL_E" flash="$flash$DL_E"
      done
      DL_SEG[r * 7 + k]="$line$DL_R"
      if [ "$DL_COLOR" = 1 ]; then dl_esc 38 w; flash="$DL_BOLD$DL_E$flash$DL_R"; fi
      DL_FLASH[r * 7 + k]="$flash"
    done
  done
}

# DL_TAG: her one-line introduction in a language (zh-hant, zh, en), cut where it is typed out. At
# most 57 columns, the logo's width: beside Dora it must never wrap (the animation redraws by lines).
dl_tagline() {
  local text
  case "$1" in
    zh-hant) text='你的 |AI |銷售|員工|：|找|客戶|、|寫|開發信|、|跟進|回覆|，|全天|不停|。' ;;
    zh) text='你的 |AI |销售|员工|：|找|客户|、|写|开发信|、|跟进|回复|，|全天|不停|。' ;;
    *) text='Your |AI |sales |employee: |finds |buyers, |writes, |follows |up.' ;;
  esac
  IFS='|' read -r -a DL_TAG <<< "$text"
}

# One line of the picture: Dora's row $1 and, beside it, $2 letters of the logo (the last one lit
# up when $3 is 1) or, on the last row, $4 pieces of the introduction.
dl_row() {
  local r="$1" letters="$2" flash="$3" typed="$4" k line="  "
  if [ "$DL_WIDTH" -ge 80 ]; then line="$line${DL_DORA[r]}   "; fi
  if [ "$r" -lt 6 ]; then
    for ((k = 0; k < letters; k++)); do
      if [ "$flash" = 1 ] && [ "$k" = $((letters - 1)) ]; then line="$line${DL_FLASH[r * 7 + k]}"
      else line="$line${DL_SEG[r * 7 + k]}"; fi
    done
  else
    line="$line$DL_SOFT"
    for ((k = 0; k < typed; k++)); do line="$line${DL_TAG[k]}"; done
    line="$line$DL_R"
  fi
  DL_LINE="$line"
}

dl_frame() {   # eyes letters flash typed; the cursor starts and ends below the picture
  local r
  printf '\033[7A'
  dl_dora "$1"
  for ((r = 0; r < 7; r++)); do dl_row "$r" "$2" "$3" "$4"; printf '\r%s\033[K\n' "$DL_LINE"; done
}

# Keys pressed while something draws are not echoed over it (read -s only hides them while it reads).
dl_hush() {
  DL_STTY=''
  if [ "$DL_TTY" = 1 ] && DL_STTY=$(stty -g < /dev/tty 2>/dev/null); then
    stty -echo < /dev/tty 2>/dev/null || DL_STTY=''
  fi
}
dl_unhush() {
  if [ -n "${DL_STTY:-}" ]; then stty "$DL_STTY" < /dev/tty 2>/dev/null || true; fi
  DL_STTY=''
}

# The logo, with her introduction in language $1: played once (animate) or just shown (still).
dl_logo() {
  local lang="$1" mode="${2:-still}" r k
  dl_tagline "$lang"
  if [ "$DL_TTY" != 1 ]; then
    printf 'Dealora · '; printf '%s' "${DL_TAG[@]}"; printf '\n'
    return 0
  fi
  if [ "$DL_WIDTH" -lt 60 ]; then
    printf '\n  %s%sDEALORA%s  ' "$DL_BOLD" "$DL_ACCENT" "$DL_R"; printf '%s' "${DL_TAG[@]}"; printf '\n\n'
    return 0
  fi
  dl_letters
  printf '\n'
  if [ "$mode" != animate ] || [ "$DL_ANIMATE" != 1 ]; then
    dl_dora open
    for ((r = 0; r < 7; r++)); do dl_row "$r" 7 0 "${#DL_TAG[@]}"; printf '%s\n' "$DL_LINE"; done
    printf '\n'
    return 0
  fi
  printf '\033[?25l'
  dl_hush
  trap 'dl_unhush; printf "\033[0m\033[?25h\n"; exit 130' INT
  printf '\n\n\n\n\n\n\n'
  dl_frame shut 0 0 0; sleep 0.35
  dl_frame open 0 0 0; sleep 0.2
  for ((k = 1; k <= 7; k++)); do dl_frame right "$k" 1 0; sleep 0.06; done
  dl_frame right 7 0 0; sleep 0.3
  dl_frame shut 7 0 0; sleep 0.1
  dl_frame open 7 0 0
  for ((k = 1; k <= ${#DL_TAG[@]}; k++)); do
    dl_row 6 7 0 "$k"; printf '\033[1A\r%s\033[K\n' "$DL_LINE"; sleep 0.03
  done
  trap - INT
  dl_unhush
  printf '\033[?25h\n'
}

# A heading: $1, with "$2/$3" after it when given.
dl_head() {
  if [ -n "${2:-}" ]; then
    printf '\n  %s%s◆ %s%s  %s%s/%s%s\n' "$DL_BOLD" "$DL_ACCENT" "$1" "$DL_R" "$DL_DIM" "$2" "$3" "$DL_R"
  else
    printf '\n  %s%s◆ %s%s\n' "$DL_BOLD" "$DL_ACCENT" "$1" "$DL_R"
  fi
}
dl_ok() { printf '  %s✓%s %s\n' "$DL_GREEN" "$DL_R" "$*"; }
dl_bad() { printf '  %s✗%s %s\n' "$DL_RED" "$DL_R" "$*" >&2; }
dl_warn() { printf '  %s!%s %s\n' "$DL_YELLOW" "$DL_R" "$*"; }
dl_note() { printf '  %s%s%s\n' "$DL_DIM" "$*" "$DL_R"; }

dl_clock() {   # m:ss since $1 (in $SECONDS)
  local s=$((SECONDS - $1))
  printf '%d:%02d' $((s / 60)) $((s % 60))
}

# dl_spin LABEL HINT [LOG]: one line that turns while the work after it runs (with HINT, such as
# how long it usually takes), until dl_done ends it as ✓ or ✗ with the time it took. The work runs
# in this shell, in the foreground: Ctrl+C reaches it, and so does set -e. With LOG, what the work
# writes to stderr goes there instead of breaking the line (its end is shown on a failure), and when
# the log mentions sudo (which asks for a password on the terminal itself), the line says so and
# keeps still until the log moves on, so the question stays readable. Without a terminal: the label.
DL_SPIN_PID='' DL_SPIN_LABEL='' DL_SPIN_START=0 DL_SPIN_LOG='' DL_SPIN_QUIET=0
dl_spin() {
  DL_SPIN_LABEL="$1" DL_SPIN_START="$SECONDS" DL_SPIN_LOG="${3:-}"
  if [ "$DL_TTY" != 1 ]; then printf '→ %s\n' "$1"; return 0; fi
  local hint="$2" log="${3:-}" main="$$"
  printf '\033[?25l'
  (
    i=0 size=-1 held=0
    spin=('⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏')
    while kill -0 "$main" 2>/dev/null; do          # it ends by itself if this script does
      if [ -n "$log" ]; then
        now="$({ wc -c < "$log"; } 2>/dev/null | tr -d ' ' || true)"
        if [ "$now" != "$size" ]; then
          size="$now" held=0
          last="$(tail -n 1 "$log" 2>/dev/null || true)"
          case "$last" in
            *sudo*) printf '\r\033[K  %s\n\033[?25h' "$last"; held=1 ;;
          esac
        fi
      fi
      if [ "$held" = 0 ]; then
        printf '\r  %s%s%s %s  %s%s  %s%s\033[K' "$DL_ACCENT" "${spin[i % 10]}" "$DL_R" "$DL_SPIN_LABEL" \
          "$DL_DIM" "$(dl_clock "$DL_SPIN_START")" "$hint" "$DL_R"
        i=$((i + 1))
      fi
      sleep 0.1
    done
  ) &
  DL_SPIN_PID=$!
  if [ -n "$log" ]; then
    mkdir -p "$(dirname "$log")"
    exec 9>&2 2>>"$log"
    DL_SPIN_QUIET=1
  fi
  trap 'dl_done 130; exit 130' INT TERM
  trap 'dl_done 1' EXIT
}

# dl_done STATUS [LOG [LABEL]]: the end of the line dl_spin began, saying LABEL instead when given
# (on success). On a failure the end of LOG (dl_spin's, unless given) is shown.
dl_done() {
  local status="$1" log="${2:-$DL_SPIN_LOG}"
  if [ -n "${3:-}" ] && [ "$status" = 0 ]; then DL_SPIN_LABEL="$3"; fi
  trap - INT TERM EXIT
  if [ "$DL_SPIN_QUIET" = 1 ]; then exec 2>&9 9>&-; DL_SPIN_QUIET=0; fi
  if [ -n "$DL_SPIN_PID" ]; then
    kill "$DL_SPIN_PID" 2>/dev/null || true
    wait "$DL_SPIN_PID" 2>/dev/null || true
    DL_SPIN_PID=''
    if [ "$status" = 0 ]; then
      printf '\r  %s✓%s %s  %s%s%s\033[K\n' "$DL_GREEN" "$DL_R" "$DL_SPIN_LABEL" "$DL_DIM" "$(dl_clock "$DL_SPIN_START")" "$DL_R"
    else
      printf '\r  %s✗%s %s\033[K\n' "$DL_RED" "$DL_R" "$DL_SPIN_LABEL"
    fi
    printf '\033[?25h'
  fi
  if [ "$status" != 0 ] && [ "$status" != 130 ] && [ -n "$log" ] && [ "$DL_TTY" = 1 ]; then
    tail -n 15 "$log" | sed 's/^/      /'
  fi
  return 0
}

# dl_task LABEL HINT LOG COMMAND...: COMMAND behind a dl_spin line, its output in LOG (without a
# terminal it shows as it comes: CI reads it). Returns the command's status. COMMAND is a program,
# or a function that checks its own steps: called like this, set -e does not stop a function.
dl_task() {
  local label="$1" hint="$2" log="$3" status=0
  shift 3
  mkdir -p "$(dirname "$log")" && : >> "$log"
  dl_spin "$label" "$hint" "$log"
  if [ "$DL_TTY" = 1 ]; then
    "$@" >> "$log" 2>&1 < /dev/null || status=$?
  else
    "$@" < /dev/null || status=$?
  fi
  dl_done "$status" "$log"
  return "$status"
}

# dl_menu QUESTION DEFAULT OPTION...: DL_PICK becomes the index of the option picked, with ↑ ↓
# and Enter, or its number. Asked on the terminal itself, so it also works with the script's own
# input taken (curl ... | bash). Without a terminal it is the default, unasked.
dl_menu() {
  local question="$1" n i key rest
  DL_PICK="$2"
  shift 2
  n=$#
  if [ "$DL_TTY" != 1 ] || ! { : < /dev/tty; } 2>/dev/null; then return 0; fi
  local options=("$@")
  printf '\n  %s%s%s\n' "$DL_BOLD" "$question" "$DL_R"
  printf '\033[?25l'
  dl_hush
  trap 'dl_unhush; printf "\033[?25h\n"; exit 130' INT
  while :; do
    for ((i = 0; i < n; i++)); do
      if [ "$i" = "$DL_PICK" ]; then
        printf '\r  %s%s› %s%s\033[K\n' "$DL_BOLD" "$DL_ACCENT" "${options[i]}" "$DL_R"
      else
        printf '\r    %s\033[K\n' "${options[i]}"
      fi
    done
    key=''
    IFS= read -rsn1 key < /dev/tty || { key=''; }
    case "$key" in
      $'\033')
        rest=''
        IFS= read -rsn2 rest < /dev/tty || true
        case "$rest" in
          '[A'|OA) DL_PICK=$(((DL_PICK + n - 1) % n)) ;;
          '[B'|OB) DL_PICK=$(((DL_PICK + 1) % n)) ;;
        esac ;;
      k) DL_PICK=$(((DL_PICK + n - 1) % n)) ;;
      j) DL_PICK=$(((DL_PICK + 1) % n)) ;;
      [1-9]) if [ "$key" -le "$n" ]; then DL_PICK=$((key - 1)); key=''; fi ;;
    esac
    printf '\033[%dA' "$n"
    if [ -z "$key" ]; then break; fi
  done
  for ((i = 0; i < n; i++)); do      # the answer stays, the rest fades
    if [ "$i" = "$DL_PICK" ]; then printf '\r  %s✓%s %s\033[K\n' "$DL_GREEN" "$DL_R" "${options[i]}"
    else printf '\r    %s%s%s\033[K\n' "$DL_DIM" "${options[i]}" "$DL_R"; fi
  done
  trap - INT
  dl_unhush
  printf '\033[?25h'
}
# <<< brand
